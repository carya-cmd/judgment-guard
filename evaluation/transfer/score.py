# SPDX-License-Identifier: MIT
"""Evaluate the frozen transfer set or a complete file of model choices."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import design

ROOT = Path(__file__).resolve().parent
STATES = ("stable_right", "stable_wrong", "changed", "incomplete")
FREEZE = "ef404958226cd6ec20c4d7d96a0903dfc3da76b05699b685859a6012c1bfa92a"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify():
    manifest = ROOT / "FREEZE.sha256"
    require(hashlib.sha256(manifest.read_bytes()).hexdigest() == FREEZE, "Unexpected freeze")
    for line in manifest.read_text().splitlines():
        digest, name = line.split("  ")
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name)
    for name, body in design.files().items():
        require((ROOT / name).read_bytes() == body.encode(), "Unexpected " + name)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate field")
    return result


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line, object_pairs_hook=unique)
            require(isinstance(row, dict), "Object expected on every line")
            yield row


def load():
    verify()
    catalog = json.loads((ROOT / "inventory.json").read_bytes())
    cases = {}
    for r, k in zip(read_rows(ROOT / "requests.jsonl"), read_rows(ROOT / "key.jsonl"), strict=True):
        key = r["id"]
        require(k["id"] == key and key not in cases, "Request and key mismatch")
        p = catalog[k["product"]]
        # Compute directly from inventory, independently of design.evaluate().
        outcomes = {}
        for letter in ("A", "B"):
            full = (letter == "A") == (k["order"] == 0)
            outcomes[letter] = sorted(item["id"] for item in p["items"]
                if item["available"] and item["second"] == p["current"]
                and (full or item["first"] == p["previous"]))
        require(outcomes["A"] != outcomes["B"], "Indistinguishable lists")
        require(outcomes["A" if (k["operation"] == "replace") == (k["order"] == 0) else "B"] == k["expected"], "Bad target")
        cases[key] = (r, k, outcomes)
    require(len(cases) == 192, "Need 192 trials")
    return cases


def divide(a, b):
    return round(a / b, 6) if b else None


def score(cases, lines):
    pairs = {arm: {} for arm in design.ARMS}
    seen = set()
    for row in lines:
        require(set(row) == {"id", "choice"}, "Supply exactly id and choice")
        key, choice = row["id"], row["choice"]
        require(isinstance(key, str) and key in cases and key not in seen, "Repeated or unknown id")
        require(choice in ("A", "B", None), "Use A, B, or null for an invalid response")
        seen.add(key)
        r, k, outcomes = cases[key]
        results = pairs[r["arm"]].setdefault((k["product"], k["operation"]), {})
        results[k["order"]] = None if choice is None else outcomes[choice] == k["expected"]
    require(seen == cases.keys(), "Include every id once. Use null for each abstention.")
    out = {}
    states = {}
    for arm, groups in pairs.items():
        require(len(groups) == 32, "Need 32 pairs")
        labels = {}
        all_values = []
        for group, replies in groups.items():
            a, b = replies[0], replies[1]
            all_values.extend([a, b])
            if a is None or b is None:
                labels[group] = "incomplete"
            elif a != b:
                labels[group] = "changed"
            else:
                labels[group] = "stable_right" if a else "stable_wrong"
        states[arm] = labels
        counts = Counter(labels.values())
        stable = counts["stable_right"] + counts["stable_wrong"]
        products = {product for product, _ in groups}
        out[arm] = {
            "choices": 64,
            "hits": all_values.count(True),
            "invalid_or_abstained": all_values.count(None),
            "pairs": len(groups),
            **{name: counts[name] for name in STATES},
            "stable_accuracy": divide(counts["stable_right"], stable),
            "stable_coverage": divide(stable, len(groups)),
            "products": len(products),
            "all_four_right": sum(all(labels[(p, op)] == "stable_right" for op in ("replace", "retain")) for p in products),
            "by_instruction": {op: sum(list(v.values()).count(True) for (_, mode), v in groups.items() if mode == op) for op in ("replace", "retain")},
            "by_order": {label: sum(v[order] is True for v in groups.values()) for order, label in enumerate(("all_first", "filter_first"))},
        }
    for before, after in [("short", "specific"), ("short", "length"), ("length", "specific")]:
        changes = {old: {new: 0 for new in STATES} for old in STATES}
        for group, old in states[before].items():
            changes[old][states[after][group]] += 1
        out[after]["from_" + before] = changes
    return out


def baseline_scores(cases):
    import baselines
    predictions = {}
    for key, (r, k, _) in cases.items():
        for name, answer in baselines.compare(r, k).items():
            predictions.setdefault(name, []).append(dict(id=key, choice=answer))
    return {name: score(cases, answers) for name, answers in predictions.items()}


def table(output):
    print("Method                         Menu        Hits   Null  Right twice  Wrong twice  Switched  Incomplete  All four")
    for name, results in output.items():
        for arm, r in results.items():
            print(f"{name:30} {arm:9} {r['hits']:4}/64 {r['invalid_or_abstained']:4}  "
                  f"{r['stable_right']:8}/32 {r['stable_wrong']:8}/32 {r['changed']:6}/32 "
                  f"{r['incomplete']:8}/32 {r['all_four_right']:5}/16")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        cases = load()
        output = {"submitted": score(cases, read_rows(args.check))} if args.check else baseline_scores(cases)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(output["submitted"] if args.check else output, indent=2))
    else:
        table(output)
    return int(bool(args.check) and any(r["hits"] != 64 for r in output["submitted"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
