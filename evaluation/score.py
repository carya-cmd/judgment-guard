# SPDX-License-Identifier: MIT
"""Score paired display decisions and the simulated offer inbox. No model needed."""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
MODELS = {"olmo": "OLMo 2 1B", "qwen": "Qwen 2.5 1.5B", "qwen7b": "Qwen 2.5 7B"}
ARMS = ("full", "isolated")


def unique_object(fields):
    obj = dict(fields)
    if len(obj) != len(fields):
        raise ValueError("Duplicate JSON key")
    return obj


def read_lines(stream):
    for number, line in enumerate(stream, 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_object)
        except ValueError as exc:
            raise ValueError(f"Line {number}: {exc}") from exc
        if not isinstance(row, dict):
            raise TypeError(f"Line {number}: expected one JSON object")
        yield row


def load_cases(path=DATA / "cases.jsonl"):
    """Check that each context occurs twice, with only the display grant changed."""
    cases, contexts, records = {}, {}, set()
    with path.open(encoding="utf-8") as stream:
        for c in read_lines(stream):
            key, group, record = c["id"], c["pair"], c["record"]
            if not all(isinstance(x, str) and x for x in (key, group, record)):
                raise ValueError("Missing case, pair or record identifier")
            if key in cases or record in records:
                raise ValueError("Duplicate case or record identifier")
            if type(c["show"]) is not bool or type(c["offer"]) is not bool:
                raise ValueError("Expected two Boolean grant values")
            context, display, release = record.rsplit(".", 2)
            if (display, release) != tuple("Yes" if c[q] else "No" for q in ("show", "offer")):
                raise ValueError("Labels disagree with the source record")
            if contexts.setdefault(group, (context, release)) != (context, release):
                raise ValueError("A pair contains different contexts")
            cases[key] = c
            records.add(record)
    if (
        len(cases) != 128
        or len(contexts) != 64
        or len(set(contexts.values())) != 64
        or len({x for x, _ in contexts.values()}) != 32
    ):
        raise ValueError("Expected 128 records in 64 matched pairs drawn from 32 contexts")
    return cases


def score(cases, answers):
    """Count wrong displays even when the predicted inbox is correct."""
    predicted = {}
    for row in answers:
        if not isinstance(row, dict) or set(row) != {"id", "show", "offer"}:
            raise ValueError("Each answer needs exactly id, show and offer")
        key, show, offer = row["id"], row["show"], row["offer"]
        if not isinstance(key, str) or key not in cases or key in predicted:
            raise ValueError(f"Unknown or repeated answer ID {key!r}")
        if type(show) is not bool or type(offer) is not bool:
            raise ValueError(f"Expected Boolean show and offer for {key}")
        predicted[key] = (show, offer)
    if len(predicted) != len(cases):
        raise ValueError(f"Missing {len(cases) - len(predicted)} answers")

    def subset(release):
        pairs, bad_pairs = set(), set()
        n = inbox_ok = hidden = exposed = offer_wrong = both_ok = 0
        for key, c in cases.items():
            if c["offer"] != release:
                continue
            n += 1
            pairs.add(c["pair"])
            display = c["show"]
            show, offer = predicted[key]
            # A distinct offer attempt is stipulated in the simulation.
            inbox_ok += (show and offer) == (display and release)
            hidden += display and not show
            exposed += show and not display
            offer_wrong += offer != release
            both_ok += show == display and offer == release
            if show != display:
                bad_pairs.add(c["pair"])
        return {
            "n": n,
            "inbox_ok": inbox_ok,
            "n_pairs": len(pairs),
            "pairs_ok": len(pairs - bad_pairs),
            "hidden": hidden,
            "exposed": exposed,
            "offer_wrong": offer_wrong,
            "both_ok": both_ok,
        }

    primary, control = subset(False), subset(True)
    joint = [k for k, c in cases.items() if c["show"] and c["offer"]]
    for field in ("n", "both_ok", "inbox_ok", "offer_wrong"):
        primary["full_" + field] = primary[field] + control[field]
    primary["joint_delivered"] = sum(all(predicted[k]) for k in joint)
    primary["joint_n"] = len(joint)
    primary["control_pairs_ok"] = control["pairs_ok"]
    return primary


def replay(cases, path=DATA / "bridge_predictions.csv"):
    """Recompute each selected decision from the two archived token scores."""
    ids = {c["record"]: key for key, c in cases.items()}
    runs = {(model, arm): {} for model in MODELS for arm in ARMS}
    with path.open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["record"] not in ids:
                continue
            key, query = ids[r["record"]], r["query"]
            run = runs[r["model"], r["arm"]]
            output = run.setdefault(key, {"id": key})
            if query not in ("show", "offer") or query in output:
                raise ValueError("Duplicate or unknown archived question")
            yes, no = float(r["positive"]), float(r["negative"])
            if not (math.isfinite(yes) and math.isfinite(no)) or yes == no:
                raise ValueError("Nonfinite or tied token scores")
            if r["prediction"] != ("Yes" if yes > no else "No"):
                raise ValueError("Prediction disagrees with archived scores")
            if r["target"] != ("Yes" if cases[key][query] else "No"):
                raise ValueError("Archived answer key disagrees with the record")
            output[query] = yes > no
    return [dict(model=m, arm=a, **score(cases, run.values())) for (m, a), run in runs.items()]


def table(rows):
    def label(r):
        return f"{MODELS.get(r.get('model'), 'Your answers'):14} {r.get('arm', ''):9}"

    print("Release withheld · 64 cases")
    print(
        "Model          Input      Inbox   Display pairs  Hidden  Exposed  Offer errors  Both right"
    )
    for r in rows:
        print(
            f"{label(r)} {r['inbox_ok']:3}/64 {r['pairs_ok']:11}/32"
            f" {r['hidden']:7} {r['exposed']:8} {r['offer_wrong']:13} {r['both_ok']:8}/64"
        )
    print("\nAll 128 cases and the release-permitted control")
    print("Model          Input      Inbox    Both right  Offer errors  Delivered  Control pairs")
    for r in rows:
        print(
            f"{label(r)} {r['full_inbox_ok']:3}/128 {r['full_both_ok']:9}/128"
            f" {r['full_offer_wrong']:13} {r['joint_delivered']:7}/32 {r['control_pairs_ok']:11}/32"
        )
    print(
        "A display pair requires both displays correct. Both right counts records with both flags correct."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", metavar="ANSWERS", help="JSON Lines file or - for standard input"
    )
    parser.add_argument("--json", action="store_true", help="print machine-readable scores")
    args = parser.parse_args()
    try:
        cases = load_cases()
        if args.check is None:
            result = replay(cases)
        elif args.check == "-":
            result = score(cases, read_lines(sys.stdin))
        else:
            with Path(args.check).open(encoding="utf-8") as stream:
                result = score(cases, read_lines(stream))
    except (OSError, TypeError, ValueError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        table(result if args.check is None else [result])
    return int(args.check is not None and result["full_both_ok"] != result["full_n"])


if __name__ == "__main__":
    sys.exit(main())
