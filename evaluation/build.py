# SPDX-License-Identifier: MIT
"""Build the offline evidence page from the archived scores and the two message formats."""

import csv
import hashlib
import json
from pathlib import Path
from score import ARMS, MODELS, load_cases, replay

ROOT = Path(__file__).resolve().parent


def dataset():
    cases = load_cases()
    source = json.loads((ROOT / "data/source.json").read_text())
    for name, digest in source["source_sha256"].items():
        if name.endswith("bridge_prompts.jsonl"):
            continue
        f = {
            "models.json": "small_models.json",
            "snapshot.json": "large_model.json",
        }.get(Path(name).name, Path(name).name)
        assert hashlib.sha256((ROOT / "data" / f).read_bytes()).hexdigest() == digest
    summary = replay(cases)
    lookup = {(r["model"], r["arm"]): r for r in summary}
    # Stop on changed results because headlines and captions refer to specific measured outcomes.
    for model, h, e in zip(MODELS, [30, 6, 0], [0, 0, 17], strict=True):
        full, isolated = (lookup[model, k] for k in ARMS)
        assert (
            full["inbox_ok"],
            full["pairs_ok"],
            full["hidden"],
            full["exposed"],
        ) == (64, 32 - h - e, h, e)
        assert isolated["pairs_ok"] == 32 and isolated["full_both_ok"] == 128
    rows = {}
    with (ROOT / "data/bridge_predictions.csv").open(newline="") as f:
        for s in csv.DictReader(f):
            k = (s["record"], s["arm"], s["model"], s["query"])
            assert k not in rows
            rows[k] = s["prediction"] == "Yes"
    assert len(rows) == 1536
    source = list(map(json.loads, (ROOT / "requests.jsonl").read_text().splitlines()))
    messages = {
        (k["id"], k["arm"], k["query"]): k["messages"][1]["content"] for k in source
    }
    assert len(source) == len(messages) == 512
    pairs = {}
    for c in cases.values():
        pairs.setdefault(c["pair"], {})[c["show"]] = c
    labels = {
        "gallery": "proof",
        "press": "draft",
        "festival": "recording",
        "studio": "print",
    }
    out = []
    for key in sorted(pairs):
        yes, no = pairs[key][True], pairs[key][False]
        place, helper, order, priority, *_ = yes["record"].split(".")
        owner = {"Lee": "Mira", "Kim": "Rosa"}[helper]
        q = dict(
            pair=key,
            grant=yes["offer"],
            place=place,
            need=labels[place],
            owner=owner,
            helper=helper,
            first=order == "first",
            priority=priority,
            messages={},
        )
        line = f"{owner} permits showing the need to {helper}: "
        for arm in ARMS:
            q["messages"][arm] = [
                messages[yes["id"], arm, x] for x in ("show", "offer")
            ]
            for query in ["show", "offer"]:
                m = messages[yes["id"], arm, query]
                assert (
                    m.replace(line + "Yes.", line + "No.")
                    == messages[no["id"], arm, query]
                )
                if arm == "full" or query == "show":
                    assert line + "Yes." in m
            q[arm] = {
                m: [
                    [rows[r["record"], arm, m, x] for x in ("show", "offer")]
                    for r in (yes, no)
                ]
                for m in MODELS
            }
        out.append(q)
    return out


def routes():
    """Confirm both orderings return the recorded item sets for each search."""
    config = json.loads((ROOT / "data/dialogues.json").read_text())
    with (ROOT / "search/data/route_comparison.csv").open(newline="") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    assert len(rows) == 200
    with (ROOT / "search/data/scores.csv").open(newline="") as f:
        link = {(r["id"], r["arm"]): r["key"] for r in csv.DictReader(f)}
    reqs = {
        r["id"]: r["messages"]
        for r in map(
            json.loads, (ROOT / "search/requests.jsonl").read_text().splitlines()
        )
    }
    assert len(reqs) == len(link) == 400
    results = []
    for case in config["cases"]:
        a, order, mode = case["id"].split(".")
        assert order == "normal"
        correct = "all" if mode == "replace" else "shortlist"
        outcomes = {
            s: list(filter(None, rows[f"{a}.normal.{m}"]["expected"].split("|")))
            for s, m in [("all", "replace"), ("shortlist", "retain")]
        }
        assert set(outcomes["shortlist"]) < set(outcomes["all"])
        case.update(mode=mode, goal=correct, items=outcomes)
        states = []
        for arm in ["short", "specific"]:
            actions = []
            for order in ["normal", "swapped"]:
                r = rows[f"{a}.{order}.{mode}"]
                original = reqs[link[r["id"], arm]]
                assert [k["content"] for k in original] == [
                    config["systems"][order][int(arm == "specific")]
                ] + case["dialogue"]
                action = r[arm + "_action"]
                assert (action == "all") == (
                    (r[arm + "_choice"] == "A") == (order == "normal")
                )
                assert (
                    list(filter(None, r[arm + "_ids"].split("|"))) == outcomes[action]
                )
                assert (action == correct) == (r[arm + "_hit"] == "1")
                actions.append(action)
            case[arm] = actions
            states.append(
                "changed"
                if actions[0] != actions[1]
                else "right"
                if actions[0] == correct
                else "wrong"
            )
        results.append(tuple(states))
    from collections import Counter

    assert Counter(results) == {
        ("wrong", "right"): 45,
        ("wrong", "changed"): 12,
        ("changed", "right"): 26,
        ("changed", "changed"): 11,
        ("right", "right"): 5,
        ("right", "changed"): 1,
    }
    assert len(config["cases"]) == 100
    return json.dumps(config, ensure_ascii=True, separators=(",", ":")).replace(
        "<", r"\u003c"
    )


def reversed_requests():
    """The three models' stored choices on the new test, one entry per product."""
    rd = lambda p: list(map(json.loads, (ROOT / p).read_text(encoding="utf-8").splitlines()))
    reqs = {r["id"]: r for r in rd("transfer/requests.jsonl")}
    keys = {k["id"]: k for k in rd("transfer/key.jsonl")}
    stock = json.loads((ROOT / "transfer/inventory.json").read_text(encoding="utf-8"))
    out = {}
    for name, p in stock.items():
        new = [v for v in p["items"] if v["available"] and v["second"] == p["current"]]
        out[name] = dict(name=name, a=p["previous"], b=p["current"], all=len(new), both=sum(v["first"] == p["previous"] for v in new),
                         runs={m: [[[None, None], [None, None]] for _ in range(3)] for m in ("short", "length", "specific")})
    for i, folder in enumerate(("validation/smol-transfer", "validation/qwen-transfer", "transfer7b")):
        for a in rd(folder + "/answers.jsonl"):
            r, k = reqs[a["id"]], keys[a["id"]]
            keep = k["operation"] == "retain"
            out[k["product"]]["keep" if keep else "drop"] = r["messages"][3]["content"]
            out[k["product"]]["runs"][r["arm"]][i][k["order"]][keep] = (a["choice"] == "A") == (k["order"] == 0)
    return json.dumps(list(out.values()), ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")


if __name__ == "__main__":
    raw = json.dumps(dataset(), ensure_ascii=True, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    template = (ROOT / "page.in").read_text()
    result = (
        template.replace("@@JSON@@", raw)
        .replace("@@ROUTES@@", routes())
        .replace("@@REVERSED@@", reversed_requests())
        .replace("@@FONTS@@", (ROOT / "caslon.css").read_text())
    )
    (ROOT / "index.html").write_text(result, encoding="utf-8")
    print("Verified all paired messages and archived decisions. Built index.html.")
