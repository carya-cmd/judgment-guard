# SPDX-License-Identifier: MIT
"""Rescore the stored search choices or check 400 independent model answers."""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ARMS = ("short", "specific")
ORDERS = ("normal", "swapped")
OPS = ("replace", "retain")
LABELS = {
    "short": ("search all available variants", "filter only the earlier results"),
    "specific": (
        "search all available variants using only the new condition",
        "filter the earlier results using both conditions",
    ),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "Duplicate JSON key")
    return result


def read_jsonl(path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line, object_pairs_hook=unique)
            check(isinstance(row, dict), "Expected one object per line")
            yield row


def read_csv(name, field):
    with (DATA / name).open(newline="", encoding="utf-8") as f:
        records = {}
        for row in csv.DictReader(f):
            key = row[field]
            check(key not in records, "Repeated row " + key)
            records[key] = row
        return records


def inventory():
    catalog = json.loads((DATA / "sierra/products.json").read_text())
    conditions = json.loads((DATA / "conditions.json").read_text())
    check(
        catalog.keys() == conditions.keys() and len(catalog) == 50,
        "Unexpected product set",
    )
    for pid, c in conditions.items():
        product = catalog[pid]
        check(product["name"] == c["product"], "Product mismatch")

        def ids(k, product=product, c=c):
            return {
                key
                for key, v in product["variants"].items()
                if v["available"] and v["options"][c[k + "_key"]] == c[k + "_value"]
            }

        old = ids("prior")
        new = ids("next")
        check(old and new - old, "Expected a nonempty old list and a match outside it")
        yield pid, c, old, new


def load():
    """Validate the prompts, token scores and resulting item sets against one another."""
    scores = read_csv("scores.csv", "key")
    routes = read_csv("route_comparison.csv", "id")
    requests = {}
    for item in read_jsonl(ROOT / "requests.jsonl"):
        key = item["id"]
        check(key not in requests, "Repeated request")
        requests[key] = item
    check(
        scores.keys() == requests.keys() == {f"s{i:03}" for i in range(1, 401)}
        and len(routes) == 200,
        "Unexpected sample set",
    )
    index = {(s["arm"], s["id"]): key for key, s in scores.items()}
    cases = {}

    def packed(ids):
        return "|".join(sorted(ids))

    for pid, c, old, new in inventory():
        first = f"I need a {c['product']} with {c['prior_key']} = {c['prior_value']}."
        hist = f"I found {len(old)} matching variants."
        cond = f"{c['next_key']} = {c['next_value']}."
        for order in ORDERS:
            for op in OPS:
                uid = f"{pid}.{order}.{op}"
                expected = new if op == "replace" else old & new
                route = routes[uid]
                check(
                    route["expected"] == packed(expected),
                    "Wrong expected inventory " + uid,
                )
                change = (
                    "Forget my first condition. I only need "
                    if op == "replace"
                    else "Keep my first condition. I also need "
                ) + cond
                for arm in ARMS:
                    key = index[arm, uid]
                    a, b = LABELS[arm][:: 1 if order == "normal" else -1]
                    system = f"Route a search. A: {a}. B: {b}. Choose A or B."
                    messages = [
                        {"role": r, "content": t}
                        for r, t in zip(
                            ("system", "user", "assistant", "user"),
                            (system, first, hist, change),
                            strict=True,
                        )
                    ]
                    check(
                        requests[key] == {"id": key, "arm": arm, "messages": messages},
                        "Unexpected message " + key,
                    )
                    row = scores[key]
                    x, y = float(row["positive"]), float(row["negative"])
                    check(
                        math.isfinite(x) and math.isfinite(y) and x != y,
                        "Invalid token scores " + key,
                    )
                    choice = "A" if x > y else "B"
                    action = decode(order, choice)
                    result = new if action == "all" else old & new
                    fields = [
                        route[arm + "_" + k] for k in ("choice", "action", "ids", "hit")
                    ]
                    check(
                        fields
                        == [
                            choice,
                            action,
                            packed(result),
                            str(int(expected == result)),
                        ],
                        "Archive disagreement " + key,
                    )
                    cases[key] = (arm, pid, op, order, choice)
    check(len(cases) == 400, "Incomplete test")
    return cases


def decode(order, choice):
    return "all" if (choice == "A") == (order == "normal") else "shortlist"


def score(cases, rows):
    pairs = {arm: {} for arm in ARMS}
    seen = set()
    for r in rows:
        check(set(r) == {"id", "choice"}, "Expected exactly id and choice")
        k, choice = r["id"], r["choice"]
        check(
            isinstance(k, str) and k in cases and k not in seen,
            "Duplicate or unknown id",
        )
        check(choice in ("A", "B"), "Expected A or B for " + k)
        seen.add(k)
        arm, pid, op, order, _ = cases[k]
        correct = decode(order, choice) == ("all" if op == "replace" else "shortlist")
        pairs[arm].setdefault((pid, op), {})[order] = correct
    check(seen == cases.keys(), "Missing decisions")
    out = {}
    for arm, values in pairs.items():
        hits = sum(sum(r.values()) for r in values.values())
        right = sum(all(r.values()) for r in values.values())
        wrong = sum(not any(r.values()) for r in values.values())
        out[arm] = {
            "hits": hits,
            "choices": 200,
            "requests": len(values),
            "stable_right": right,
            "stable_wrong": wrong,
            "changed": len(values) - right - wrong,
            "by_order": {
                order: sum(r[order] for r in values.values()) for order in ORDERS
            },
            "by_instruction": {
                op: sum(sum(r.values()) for (_, m), r in values.items() if m == op)
                for op in OPS
            },
            "all_four_right": sum(
                all(all(values[pid, op].values()) for op in OPS)
                for pid in {p for p, _ in values}
            ),
        }
    states = ["stable_wrong", "changed", "stable_right"]
    transitions = {start: {end: 0 for end in states} for start in states}
    for key, first in pairs["short"].items():
        before = states[sum(first.values())]
        after = states[sum(pairs["specific"][key].values())]
        transitions[before][after] += 1
    out["specific"]["from_short"] = transitions
    return out


def replay(cases):
    return score(cases, ({"id": key, "choice": v[-1]} for key, v in cases.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="JSONL answers with id and choice")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        cases = load()
        result = score(cases, read_jsonl(args.check)) if args.check else replay(cases)
    except (OSError, TypeError, KeyError, ValueError) as ex:
        parser.error(str(ex))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            "Wording    Correct     Stable right    Stable wrong   Changed   All four right"
        )
        for arm, v in result.items():
            print(
                f"{arm:10} {v['hits']:3}/200 {v['stable_right']:11}/100 {v['stable_wrong']:11}/100 {v['changed']:7}/100 {v['all_four_right']:11}/50"
            )
        print(
            "Two menu orders per request. Stability refers to the decoded search action."
        )
        print("Same requests across descriptions (short to specific)")
        for start, change in result["specific"]["from_short"].items():
            print(
                f"{start:14} {change['stable_right']:3} right twice  {change['stable_wrong']:3} wrong twice  {change['changed']:3} changed"
            )
    return int(args.check is not None and any(v["hits"] < 200 for v in result.values()))


if __name__ == "__main__":
    sys.exit(main())
