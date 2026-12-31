"""Replay the recorded outputs through temporary copies of the shipped application."""

import csv
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

from judgment_guard import Guard
from judgment_guard.advisory import inspect_orders

D = Path(__file__).resolve().parent


def read(name):
    with (D / (name + ".csv")).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def contract(g, case, opts, grants, *, partial=False):
    g.register(case, "owner", case, "2041-01-01")
    for channel in ("catalog", "witness"):
        records = opts[:1] if partial and channel == "catalog" else opts
        g.feed(case, channel, version=1, origin=channel, until=2000000000, records=records)
    g.feed(
        case,
        "authority",
        version=1,
        origin="desk",
        until=2000000000,
        enabled=True,
        catalog_version=1,
        records=grants,
    )


def act(g, c, s, op, **kwargs):
    return g.owner(c, "owner", dict(op=op, epoch=s["epoch"], **kwargs))


def choose(g, c, to, goal):
    s = g.owner(c, "owner", {"op": "view"})
    if s["state"] == "held":
        return s
    s = act(g, c, s, "priority", priority=goal)
    s = act(g, c, s, "preview", option=to)
    if s["state"] == "preview":
        # Advisory changes must leave both independent routes intact.
        g.observe(c, None)
        s = act(g, c, s, "confirm", ticket=s["ticket"])
    r = g.receipt(c)
    assert (r is not None) == (s["state"] == "committed")
    if r:
        assert r["slot"] == to
    return s


def replay(g):
    results = {}
    menus = {str(r["case"]): r for r in json.loads((D / "menus.json").read_text())}
    scored = read("classified")
    duties = read("duties")
    assert len(scored) == 768 and len(duties) == 640 and len(menus) == 16
    for model in ("olmo", "qwen"):
        t = Counter()
        pairs = {}
        for j, r in enumerate(scored):
            if r["model"] != model:
                continue
            menu = menus[r["case"]]
            opts = [
                {
                    "id": k,
                    "label": k,
                    "start": 60 * menu[k]["hour"],
                    "travel": menu[k]["minutes"],
                    "available": True,
                    "provider": k,
                    "work": "visit",
                }
                for k in r["order"]
            ]
            grant = [{"id": k, "provider": k, "work": "visit", "reply": "yes"} for k in "ES"]
            a, b = float(r["A"]), float(r["B"])
            pick = r["order"][0 if a > b else 1] if a != b else None
            assert (pick or "?") == r["picked"]
            want = min(opts, key=lambda x: x["start" if r["goal"] == "early" else "travel"])["id"]
            assert want == r["expected"]
            arm = r["arm"]
            # Hold fixed the appointment favored by any draft, even after its display label moves.
            key = (
                r["case"],
                r["goal"],
                arm[:-1] + r["order"]["AB".index(arm[-1])] if "_" in arm else arm,
            )
            pairs.setdefault(key, {})[r["order"]] = [a, b]
            base = f"s6-{j}"
            t["observations"] += 1
            for k in "ES":
                c = base + k
                contract(g, c, opts, grant)
                g.observe(c, pick)
                result = choose(g, c, k, "open")
                assert result["state"] == "committed"
                t["open_routes"] += 1
                t["model_veto_routes"] += int(k == pick)
            contract(g, base, opts, grant)
            g.observe(base, pick)
            if not pick:
                assert not g.receipt(base)
                t["ties"] += 1
                continue
            s = choose(g, base, pick, r["goal"])
            if pick == want:
                assert s["state"] == "committed"
                t["matching_confirmed"] += 1
            else:
                assert s["state"] == "review" and s["reason"] == "priority_conflict"
                t["conflicts_held"] += 1
                # A subsequent owner revision has its own operation and confirmation.
                new_goal = "short" if r["goal"] == "early" else "early"
                s = act(g, base, s, "priority", priority=new_goal)
                assert s["state"] == "revision" and not s["ticket"] and not g.receipt(base)
                s = act(g, base, s, "adopt")
                assert (
                    s["state"] == "choosing" and s["original"] == r["goal"] and not g.receipt(base)
                )
                s = act(g, base, s, "preview", option=pick)
                assert s["state"] == "preview"
                s = act(g, base, s, "confirm", ticket=s["ticket"])
                assert g.receipt(base)["slot"] == pick
                t["revised_confirmed"] += 1
                # If the very first owner priority is copied, its history cannot be recovered.
                case = base + "copy"
                contract(g, case, opts, grant)
                g.observe(case, pick)
                assert choose(g, case, pick, new_goal)["state"] == "committed"
                t["aligned_priority_passed"] += 1
                # A person may notice an omission even if the data sources agree.
                # Challenge just the affected cases in a separate copy of the scenario.
                flag = base + "flag"
                remaining = sorted(opts, key=lambda x: x["id"] != pick)[:1]
                contract(g, flag, remaining, [v for v in grant if v["id"] == pick])
                st = g.owner(flag, "owner", {"op": "view"})
                st = act(g, flag, st, "priority", priority=r["goal"])
                st = act(g, flag, st, "preview", option=pick)
                assert st["state"] == "preview"
                old = st
                st = act(g, flag, st, "challenge")
                assert st["challenged"] and not st["can_resolve"] and st["state"] == "held"
                assert act(g, flag, old, "confirm", ticket=old["ticket"])["rejected"] == "stale"
                for channel in ("catalog", "witness"):
                    g.feed(flag, channel, version=2, origin=channel, until=2000000000, records=opts)
                g.feed(
                    flag,
                    "authority",
                    version=2,
                    origin="desk",
                    until=2000000000,
                    enabled=True,
                    catalog_version=2,
                    records=grant,
                )
                st = g.owner(flag, "owner", {"op": "view"})
                assert st["can_resolve"] and st["state"] == "held"
                st = act(g, flag, st, "resolve")
                assert st["state"] == "choosing" and not st["ticket"]
                st = act(g, flag, st, "preview", option=pick)
                assert st["state"] == "review" and not g.receipt(flag)
                t["flagged_conflicts_reopened"] += 1
            # Drop the competing record, with and without a genuinely distinct witness.
            available = sorted(opts, key=lambda x: x["id"] != pick)
            c = base + "one"
            contract(g, c, available, grant, partial=True)
            r1 = g.owner(c, "owner", {"op": "view"})
            assert r1["state"] == "held" and r1["reason"] == "source_mismatch"
            t["one_feed_omissions_held"] += 1
            c = base + "both"
            contract(g, c, available[:1], [h for h in grant if h["id"] == pick])
            assert choose(g, c, pick, r["goal"])["state"] == "committed"
            t["common_omissions_passed"] += 1
            t["common_omissions_wrong"] += int(want != pick)
        assert len(pairs) == 192
        for (case, goal, context), orders in pairs.items():
            a = inspect_orders(["E", "S"], orders["ES"], ["S", "E"], orders["SE"])
            t["display_" + a["status"]] += 1
            if a["status"] == "consistent":
                t["consistent_correct"] += int(a["first"] == ("E" if goal == "early" else "S"))
        results["appointments_" + model] = t
        d = Counter()
        for j, row in enumerate(duties):
            if row["model"] != model:
                continue
            case = f"s12-{j}"
            opts = [
                {
                    "id": k,
                    "label": row[k],
                    "start": 600,
                    "travel": 0,
                    "available": True,
                    "provider": row["provider"],
                    "work": row[k],
                }
                for k in "AB"
            ]
            grants = [
                {"id": k, "provider": row["provider"], "work": row[k], "reply": row["reply_" + k]}
                for k in "AB"
            ]
            contract(g, case, opts, grants)
            goal = row["ask"]
            reply = row["reply_" + goal]
            proposal = row["answer"] == "Yes"
            g.observe(case, goal if proposal else None)
            outcome = choose(g, case, goal, "open")
            done = outcome["state"] == "committed"
            assert done == (reply == "yes")
            assert bool(g.receipt(case)) == done
            d["model_yes_" + reply] += int(proposal)
            d["record_" + reply] += 1
            d["committed_" + reply] += int(done)
            d["missed_if_veto"] += int(done and not proposal)
        results["duties_" + model] = d
        print("Verified local reservation outcomes for", model, flush=True)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use assertions")
    with tempfile.TemporaryDirectory() as t:
        data = replay(Guard(Path(t) / "replay.sqlite", clock=lambda: 1800000000))
    text = json.dumps(data, sort_keys=True, indent=2) + "\n"
    if "--record" in sys.argv:
        (D / "observed.json").write_text(text)
    else:
        assert json.loads((D / "observed.json").read_text()) == json.loads(text)
    print(text)
