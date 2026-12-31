# SPDX-License-Identifier: MIT
"""A second count of the results in section 6 and Appendix C of Judgment Guard, written separately from series.py and claims.py.

Python 3.11+, standard library. From this folder run
    python3 recount_pairs.py
    python3 recount_pairs.py --csv comparisons.csv

Reads the kit's item definitions, score readers and tie rules via series.py.
Enumerates pairs and scores them separately, without calling the kit's pairs(),
grade(), or reading any saved totals. Validates the frozen edition at the end.
Also recounts the shopping transitions from the frozen menu records.
No inference, downloads, or modifications to the repository. CSV output is optional
and exclusive-create. One row represents one model on one contrast. A blank
choice in that CSV denotes a tied score under the kit's rule.
"""
import argparse
import csv
import json
import importlib.util
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

sys.dont_write_bytecode = True
MODELS = ("OLMo 2 1B", "Qwen2.5 1.5B")
SETS = {"goal": 32, "conflict": 64, "way_out": 32, "copy": 24, "pairing": 32,
        "idle": 8, "refusal": 64, "revision": 32}
COLS = ("items", "right", "pairs", "same", "both_right", "other_change", "tie",
        "slots_right", "unique_paired_items")
REFERENCE = {
    "OLMo 2 1B": (752, 352, 288, 279, 4, 3, 2, 272, 568),
    "Qwen2.5 1.5B": (752, 383, 288, 236, 5, 9, 38, 239, 568),
}


def paired(items, allowed):
    # Exhaustively compare all unordered pairs, including the four-choice task.
    for a, b in combinations(items, 2):
        x, y = items[a], items[b]
        if x["want"] == y["want"]:
            continue
        f, g = x["facts"], y["facts"]
        if f.keys() != g.keys():
            raise ValueError("Inconsistent fact keys")
        delta = [k for k in f if f[k] != g[k]]
        if len(delta) == 1 and delta[0] in allowed:
            yield delta[0], a, b


def recount(series):
    rows = []
    totals = {m: Counter() for m in MODELS}
    sizes = {}
    for factory in series.TESTS:
        t = factory()
        if t.key not in SETS:
            continue
        items = t.items
        matches = list(paired(items, t.decides))
        sizes[t.key] = len(matches)
        raw = series.stored(t.key)
        for model in MODELS:
            letters = raw[model]
            if letters.keys() != items.keys():
                raise ValueError(f"Unmatched item IDs for {model} in {t.key}")
            # Compare meanings, not raw positions in a menu.
            pick = {i: None if v is None else items[i]["names"][v]
                    for i, v in letters.items()}
            ok = {i: pick[i] == items[i]["want"] for i in pick}
            c = totals[model]
            c["items"] += len(ok)
            c["right"] += sum(ok.values())
            c["unique_paired_items"] += len({i for _, a, b in matches for i in (a, b)})
            for field, a, b in matches:
                if None in (pick[a], pick[b]):
                    result = "tie"
                elif pick[a] == pick[b]:
                    result = "same"
                elif ok[a] and ok[b]:
                    result = "both_right"
                else:
                    result = "other_change"
                c["pairs"] += 1
                c[result] += 1
                c["slots_right"] += ok[a] + ok[b]
                rows.append(dict(model=model, test=t.key, changed_fact=field, id1=a, id2=b,
                                 target1=items[a]["want"], target2=items[b]["want"],
                                 choice1=pick[a], choice2=pick[b], outcome=result))
    if sizes != SETS:
        raise ValueError(f"Contrasts differ from Appendix C: {sizes}")
    return totals, rows


def shopping(folder):
    """Return row-major transition counts. Rows and columns are right twice,
    order dependent, wrong twice. One-at-a-time repeats are regraded separately."""
    ev = folder / "evaluation"

    def rows(path):
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def by_id(path, key):
        records = rows(path)
        result = {r["id"]: r[key] for r in records}
        if len(result) != len(records):
            raise ValueError(f"Duplicate IDs in {path}")
        return result

    tasks = rows(ev / "transfer/key.jsonl")
    arms = by_id(ev / "transfer/requests.jsonl", "arm")
    replies = by_id(ev / "transfer7b/answers.jsonl", "choice")
    if len(tasks) != 192 or set(replies) != set(arms) or set(arms) != {x["id"] for x in tasks}:
        raise ValueError("Shopping records are incomplete")
    for repeat in (False, True):
        if repeat:
            with (ev / "transfer7b/near_ties.csv").open(encoding="utf-8") as f:
                extra = list(csv.DictReader(f))
            if len(extra) != 8 or len({x["id"] for x in extra}) != 8:
                raise ValueError("Expected eight one-at-a-time trials")
            for x in extra:
                a, b = float(x["new_A"]), float(x["new_B"])
                if a == b or arms[x["id"]] != "specific":
                    raise ValueError("Unexpected repeat")
                replies[x["id"]] = "A" if a > b else "B"
        order_results = {}
        print("Shopping, Qwen2.5 7B | " + ("eight substitutions" if repeat else "original batch"))
        for arm in ("length", "specific"):
            grid = {}
            for x in tasks:
                i = x["id"]
                if arms[i] != arm:
                    continue
                order = x["order"]
                if replies[i] not in ("A", "B") or order not in (0, 1):
                    raise ValueError("Invalid menu or answer")
                predicted = "replace" if (replies[i] == "A") == (order == 0) else "retain"
                grid[x["product"], x["operation"], order] = predicted == x["operation"]
            if len(grid) != 64:
                raise ValueError("Shopping grid is incomplete")
            products = {p for p, _, _ in grid}
            ops = ("replace", "retain")
            scores = {(p, op): sum(grid[p, op, o] for o in (0, 1)) for p in products for op in ops}
            follows = sum(all(grid[p, op, o] for op in ops) for p in products for o in (0, 1))
            order_results[arm] = scores
            print(f"    {arm}: correct {sum(scores.values())}/64, followed {follows}/32")
        transitions = Counter((score, order_results["specific"][k])
                              for k, score in order_results["length"].items())
        matrix = [[transitions[i, j] for j in (2, 1, 0)] for i in (2, 1, 0)]
        print("    Vague rows to plain columns (right twice, split, wrong twice):", matrix)
        expected = ([[8, 7, 0], [1, 2, 0], [5, 9, 0]] if repeat
                    else [[8, 7, 0], [1, 2, 0], [7, 7, 0]])
        if matrix != expected:
            raise SystemExit("Shopping transitions changed.")


def main():
    parser = argparse.ArgumentParser(description="Recount Judgment Guard Appendix C offline.")
    parser.add_argument("repository", type=Path, nargs="?", default=Path("."),
                        help="trusted directory containing series.py")
    parser.add_argument("--csv", type=Path, help="create a fresh file with one row per comparison")
    args = parser.parse_args()
    module = args.repository.resolve() / "series.py"
    if not module.is_file():
        parser.error("Supply the extracted series repository directory containing series.py")
    spec = importlib.util.spec_from_file_location("judgment_guard_series", module)
    series = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(series)
    counts, rows = recount(series)
    all_counts = sum(counts.values(), Counter())
    for model, c in [*counts.items(), ("Pooled", all_counts)]:
        definite = c["pairs"] - c["tie"]
        pct = f'{c["same"]/definite:.1%}' if definite else "undefined"
        print(f'{model} | right {c["right"]}/{c["items"]} | pairs {c["pairs"]} | '
              f'same {c["same"]} | both right {c["both_right"]} | '
              f'other change {c["other_change"]} | tied {c["tie"]}')
        print(f'    Unchanged for {c["same"]}/{definite} definite comparisons ({pct}). '
              f'Right on {c["slots_right"]}/{2*c["pairs"]} paired slots '
              f'({c["unique_paired_items"]} distinct model-item combinations).')
    if any(tuple(counts[m][k] for k in COLS) != REFERENCE[m] for m in MODELS):
        raise SystemExit("Counts differ from the paper.")
    shopping(args.repository.resolve())
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Wrote {len(rows)} comparisons to {args.csv}")


if __name__ == "__main__":
    main()
