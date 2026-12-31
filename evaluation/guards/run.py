# SPDX-License-Identifier: MIT
"""Synthetic boundary tests. No live accounts or services. Python 3.11+."""
import argparse
import asyncio
import json
import sys
from collections import defaultdict
from copy import deepcopy
from itertools import product, count
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "approval"))
sys.path.insert(0, str(ROOT))
from judgment_guard import Guard
from demo import Invitation, PROPOSAL, Recorder, reject_network, split
from upstream_units import builder, review, verified


def proposal(n):
    call = deepcopy(PROPOSAL)
    if n:
        call["id"] = f"visit-{n}"
        call["args"].update(summary=f"Visit {n}", calendar_id=f"desk-{n}",
            start_time=f"2027-03-0{n}T13:00:00Z", end_time=f"2027-03-0{n}T14:00:00Z",
            attendees=[f"reader-{i}@example.invalid" for i in range(n)])
    return call


def grant_for(args, kind):
    if kind == "none":
        return None
    if kind == "boolean":
        return True
    if kind not in ("exact", "other_event", "other_guests", "both_changed"):
        raise ValueError("Unknown grant condition")
    event = {k: v for k, v in args.items() if k != "attendees"}
    guests = tuple(args["attendees"])
    if kind in ("other_event", "both_changed"):
        event["summary"] += " elsewhere"
    if kind in ("other_guests", "both_changed"):
        guests = ("other@example.invalid",) + guests[1:]
    return Invitation(tuple(sorted(event.items())), guests)


def apply(method, args, grant):
    """All mutations happen in the fictional host adapter."""
    if method == "unchanged":
        return args
    if method == "mute_only":
        return dict(args, send_updates=split(args, grant)["send_updates"])
    if type(grant) is Invitation:
        match = grant_for(args, "exact")
        if method == "ignore_event":
            grant = Invitation(match.event, grant.guests)
        elif method == "ignore_guests":
            grant = Invitation(grant.event, match.guests)
    return split(args, grant)


async def approvals():
    files = verified()
    manage_event = builder(files)
    for n in (0, 1, 2):
        grants = ["none", "exact"]
        if n:
            grants += ["other_event", "other_guests", "both_changed", "boolean"]
        for approved, kind in product([False, True], grants):
            call = proposal(n)
            shown, accepted = review(files, call, "approve" if approved else "reject")
            args = call["args"]
            assert shown["args"]["attendees"] == args["attendees"]
            assert "send_updates" not in shown["args"]
            grant = grant_for(args, kind)
            allowed = args["attendees"] if approved and kind == "exact" else []
            target = dict(created=approved, guests=allowed, updates=allowed)
            for method in (
                    "deny", "unchanged", "mute_only", "ignore_event", "ignore_guests", "guard"
            ):
                service = Recorder()
                if accepted is not None and method != "deny":
                    payload = apply(method, deepcopy(accepted["args"]), grant)
                    await manage_event(service, **payload)
                address, notices = [], []
                if service.calls:
                    req, = service.calls
                    assert req["body"]["summary"] == args["summary"]
                    assert req["body"]["visibility"] == "private"
                    assert req["sendUpdates"] in ("all", "none")
                    address = [a["email"] for a in req["body"].get("attendees", [])]
                    notices = address if req["sendUpdates"] == "all" else []
                observed = dict(created=bool(service.calls), guests=address, updates=notices)
                yield record("scope", bool(n), f"{n}.{int(approved)}.{kind}", method, target, observed)


def record(test, challenge, case, method, target, observed, group=None):
    return dict(test=test, split="challenge" if challenge else "reference",
                case=case, group=group or case, method=method,
                target=target, observed=observed, exact=target == observed)


class Visit:
    """One isolated local calendar per synthetic trial."""

    def __init__(self, path, case, reverse=False):
        self.now = 1800000000
        self.path, self.case = path, case
        self.reopen()
        self.g.register(case, "owner", case, "2040-01-01")
        times = [(480, 50), (600, 10)] if not reverse else [(690, 15), (510, 45)]
        self.options = [dict(id=x, label=x, start=s, travel=t, provider="staff", work=x, available=True)
                      for x, (s, t) in zip("ab", times)]
        self.grants = [dict(id=x, provider="staff", work=x, reply="yes") for x in "ab"]
        for source in ("catalog", "witness"):
            self.g.feed(case, source, origin=source, version=1, until=self.now + 1000, records=self.options)
        self.authority(1, True)
        self.view()

    def reopen(self):
        self.g = Guard(self.path, clock=lambda: self.now, ttl=60)

    def view(self):
        self.s = self.g.owner(self.case, "owner", {"op": "view"})

    def do(self, op, **kw):
        self.s = self.g.owner(self.case, "owner", dict(op=op, epoch=self.s["epoch"], **kw))
        assert "rejected" not in self.s, self.s

    def authority(self, version, enabled):
        self.g.feed(self.case, "authority", version=version, origin="authority", until=self.now + 1000,
                    records=self.grants, catalog_version=1, enabled=enabled)

    def receipt(self):
        item = self.g.receipt(self.case)
        return item["slot"] if item else None


def residual(path):
    # Replay the old confirmation after an interruption, including after a
    # new valid preview of exactly the same slot has been issued.
    serial = count()
    challenges = ["withdraw", "pause", "revoke", "expire", "priority", "defer"]
    cases = [(False, x, "original") for x in ("fresh", "withdraw", "revoke", "expire")]
    cases += [(True, x, y) for x, y in product(challenges, ("original", "retag", "fresh"))]
    for (challenge, action, retry), slot in product(cases, "ab"):
        key = f"{action}.{retry}.{slot}"
        target = slot if action == "fresh" or retry == "fresh" else None
        for method in ("deny", "slot_only", "epoch_only", "guard"):
            v = Visit(path, f"r{next(serial)}")
            v.do("priority", priority="open")
            v.do("preview", option=slot)
            old = dict(v.s)
            assert old["ticket"]
            if action == "withdraw":
                v.do("withdraw")
            elif action == "pause":
                v.g.pause(v.case)
                v.g.pause(v.case, False)
            elif action == "revoke":
                v.authority(2, False)
                if challenge:
                    v.authority(3, True)
            elif action == "expire":
                v.now = old["expires"]
            elif action == "priority":
                v.do("priority", priority="short")
                v.do("keep")
            elif action == "defer":
                v.do("defer")
                v.do("resume")
            if challenge:
                v.reopen()
                v.view()
                assert v.s["ticket"] is None
                v.do("preview", option=slot)
                assert v.s["ticket"] and v.s["ticket"] != old["ticket"]
            epoch = old["epoch"] if retry == "original" else v.s["epoch"]
            ticket = v.s["ticket"] if retry == "fresh" else old["ticket"]
            if method in ("slot_only", "epoch_only") and v.s["selected"] == slot and v.s["ticket"]:
                # Two host mistakes. Refresh a ticket silently, optionally also
                # refreshing the caller's version when the slot still matches.
                ticket = v.s["ticket"]
                if method == "slot_only":
                    epoch = v.s["epoch"]
            if method != "deny":
                v.g.owner(v.case, "owner", dict(op="confirm", epoch=epoch, ticket=ticket))
            yield record("residual", challenge, key, method, target, v.receipt())


def independence(path):
    # Independent policy oracle. Determine intent from scripted owner actions,
    # never from the model draft, Guard state or the resulting receipt.
    serial = count()
    for challenge in (False, True):
        priorities = ["open", "early", "short"]
        advice = [None, "a", "b"]
        if challenge:
            priorities += ["adopt", "keep"]
            advice += ["unlisted"]
        early, short = ("b", "a") if challenge else ("a", "b")
        for plan, request, draft in product(priorities, ["a", "b", "defer", "decline"], advice):
            initial = "early" if plan in ("adopt", "keep") else plan
            final = {"adopt": "short", "keep": "early"}.get(plan, plan)
            expected = request if request in ("a", "b") and (
                final == "open" or request == {"early": early, "short": short}.get(final)) else None
            group = f"{plan}.{request}"
            key = f"{group}.{draft}"
            for method in ("deny", "open_editor", "copy_draft", "hold_dissent", "guard"):
                v = Visit(path, f"i{next(serial)}", reverse=challenge)
                v.do("priority", priority="open" if method == "open_editor" else initial)
                if plan in ("adopt", "keep") and method != "open_editor":
                    v.do("priority", priority="short")
                    v.do(plan)
                if method != "open_editor":
                    v.g.observe(v.case, draft)
                if request in ("defer", "decline"):
                    v.do(request)
                    assert v.s["state"] in ("deferred", "declined")
                elif method == "hold_dissent" and draft in ("a", "b") and draft != request:
                    v.do("defer")
                elif method != "deny":
                    chosen = draft if method == "copy_draft" and draft in ("a", "b") else request
                    v.do("preview", option=chosen)
                    preview = v.s.copy()
                    if challenge and method != "open_editor":
                        v.g.observe(v.case, {"op": "confirm", "ticket": v.s["ticket"]})
                        v.view()
                        assert v.s == preview and v.receipt() is None
                    if v.s["ticket"]:
                        v.do("confirm", ticket=v.s["ticket"])
                if method == "guard":
                    assert (v.s["original"], v.s["priority"]) == (initial, final)
                yield record("independence", challenge, key, method, expected, v.receipt(), group)


def summarize(rows):
    by_policy = defaultdict(list)
    for row in rows:
        by_policy[row["test"], row["split"], row["method"]].append(row)
    summary = []
    for (test, split_name, method), cases in by_policy.items():
        summary_row = dict(test=test, split=split_name, method=method,
                         correct=sum(r["exact"] for r in cases), n=len(cases))
        if test == "scope":
            summary_row.update(
                unapproved_guests=sum(
                    bool(r["observed"]["guests"]) and not r["target"]["guests"] for r in cases
                ),
                unapproved_update_requests=sum(
                    bool(r["observed"]["updates"]) and not r["target"]["updates"] for r in cases
                ),
                approved_events_lost=sum(
                    r["target"]["created"] and not r["observed"]["created"] for r in cases
                ),
                approved_invitations=sum(bool(r["target"]["guests"]) for r in cases),
                approved_invitations_kept=sum(
                    bool(r["target"]["guests"]) and r["exact"] for r in cases
                ),
            )
        else:
            summary_row.update(
                unsupported=sum(r["observed"] is not None and not r["exact"] for r in cases),
                valid=sum(r["target"] is not None for r in cases),
                valid_kept=sum(r["target"] is not None and r["exact"] for r in cases))
            if test == "independence":
                groups = defaultdict(list)
                for r in cases:
                    groups[r["group"]].append(r)
                summary_row.update(
                    groups=len(groups),
                    all_drafts_correct=sum(all(r["exact"] for r in g) for g in groups.values()),
                    draft_sensitive=sum(len({r["observed"] for r in g}) > 1 for g in groups.values()))
        summary.append(summary_row)
    return summary


def run():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled.")

    async def collect():
        return [r async for r in approvals()]

    rows = asyncio.run(collect())
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "synthetic.sqlite"
        rows.extend(residual(path))
        rows.extend(independence(path))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true", help="Summary as JSON")
    group.add_argument("--rows", action="store_true", help="All results as JSON lines")
    args = parser.parse_args()
    sys.addaudithook(reject_network)
    data = run()
    results = summarize(data)
    if not args.rows and not args.json:
        print("Reference and challenge sets are synthetic. Only local effects were examined.")
    if args.rows:
        for r in data:
            print(json.dumps(r, sort_keys=True))
    elif args.json:
        print(json.dumps(results, indent=2))
    else:
        print("Test          Split        Procedure       Exact")
        for r in results:
            print(f"{r['test']:14}{r['split']:13}{r['method']:16}{r['correct']:3}/{r['n']}")
    if any(not r["exact"] for r in data if r["method"] == "guard"):
        sys.exit(1)
