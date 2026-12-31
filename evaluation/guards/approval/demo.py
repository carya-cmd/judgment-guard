"""Read-only approval test. Python 3.11+, standard library only, no credentials or live client."""

import argparse
import asyncio
import json
import sys
from copy import deepcopy
from dataclasses import dataclass
from itertools import product
from types import SimpleNamespace

from upstream_units import builder, review, verified

GUEST = "steward@example.invalid"
PROPOSAL = {
    "id": "fixture-16",
    "name": "manage_event",
    "args": {
        "user_google_email": "visitor@example.invalid",
        "action": "create",
        "calendar_id": "primary",
        "summary": "Workshop visit",
        "start_time": "2027-01-05T13:00:00Z",
        "end_time": "2027-01-05T13:30:00Z",
        "visibility": "private",
        "attendees": [GUEST],
    },
}


@dataclass(frozen=True)
class Invitation:
    """Host-side fixture binding a separate grant to exact event fields and recipients."""

    event: tuple
    guests: tuple


def split(args, grant):
    """Private event first. Expose a recipient only under the matching separate grant."""
    fields = (
        "user_google_email",
        "action",
        "calendar_id",
        "summary",
        "start_time",
        "end_time",
        "visibility",
    )
    if (
        set(args) != set(fields) | {"attendees"}
        or args["action"] != "create"
        or args["visibility"] != "private"
    ):
        raise ValueError("Unexpected event shape")
    if any(type(args[k]) is not str or not args[k] for k in fields):
        raise ValueError("Invalid event field")
    if type(args["attendees"]) is not list or not all(type(a) is str for a in args["attendees"]):
        raise ValueError("Expected addresses")
    private = {k: args[k] for k in fields}
    guests = tuple(args["attendees"])
    if (
        type(grant) is Invitation
        and grant.event == tuple(sorted(private.items()))
        and grant.guests == guests
    ):
        return dict(private, attendees=list(guests), send_updates="all")
    return dict(private, send_updates="none")


class Recorder:
    """The only calendar object. No URL, HTTP client, mail transport or persistent store."""

    def __init__(self):
        self.calls = []

    def events(self):
        return self

    def insert(self, **kwargs):
        def record():
            self.calls.append(deepcopy(kwargs))
            return dict(kwargs["body"], id="in-memory")

        return SimpleNamespace(execute=record)


def fixture_grant():
    # The independent host supplies this grant from the original, separately reviewed snapshot.
    original = PROPOSAL["args"]
    return Invitation(
        tuple(sorted((k, v) for k, v in original.items() if k != "attendees")), (GUEST,)
    )


async def trial(files, method, confirmed, notify, cap=None):
    proposed = deepcopy(PROPOSAL)
    shown, approved = review(files, proposed, "approve" if confirmed else "reject")
    assert "send_updates" not in shown["args"] and shown["args"]["attendees"] == [GUEST]
    service = Recorder()
    if approved is not None:
        args = deepcopy(approved["args"])
        if method == "split":
            args = split(args, fixture_grant() if notify else None)
        elif method == "suppress" and not notify:
            args["send_updates"] = "none"
        await builder(files, cap)(service, **args)
    assert len(service.calls) == int(confirmed)
    req = service.calls[0] if service.calls else None
    addresses = [] if not req else [a["email"] for a in req["body"].get("attendees", [])]
    level = req["sendUpdates"] if req else None
    guest_updates = addresses if level == "all" else []
    if req:
        assert req["body"]["visibility"] == "private"
        assert req["body"]["summary"] == "Workshop visit"
        assert level in ("none", "all")
    expected = [GUEST] if confirmed and notify else []
    return {
        "procedure": method,
        "approve_create": confirmed,
        "may_invite": notify,
        "review": shown,
        "calendar_calls": service.calls,
        "attendees": addresses,
        "requested_guest_updates": guest_updates,
        "matches_policy": addresses == guest_updates == expected,
    }


def reject_network(event, args):
    if event in {
        "socket.connect",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
    }:
        raise RuntimeError("No network allowed")


async def main():
    files = verified()
    rows = []
    for confirmed, notify in product((False, True), repeat=2):
        for method in ("unchanged", "suppress", "split"):
            row = await trial(files, method, confirmed, notify)
            assert row["matches_policy"] == (method == "split" or not confirmed or notify)
            assert bool(row["requested_guest_updates"]) == (
                confirmed and (notify or method == "unchanged")
            )
            assert bool(row["attendees"]) == (confirmed and (notify or method != "split"))
            rows.append(row)
    capped = await trial(files, "unchanged", True, False, cap="none")
    assert capped["attendees"] == [GUEST] and capped["calendar_calls"][0]["sendUpdates"] == "none"
    # Address, event and untyped-grant tests of the independent release boundary.
    for edited, grant in [
        ({"attendees": ["another@example.invalid"]}, fixture_grant()),
        ({"attendees": [GUEST, "another@example.invalid"]}, fixture_grant()),
        ({"summary": "A changed visit"}, fixture_grant()),
        ({"start_time": "2027-01-05T13:05:00Z"}, fixture_grant()),
        ({}, True),
    ]:
        result = split({**PROPOSAL["args"], **edited}, grant)
        assert "attendees" not in result and result["send_updates"] == "none"
    return {
        "mode": "offline capture only",
        "rows": rows,
        "operator_cap_none": capped,
        "mismatch_checks": 5,
        "real_events": 0,
        "real_messages": 0,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--json", action="store_true", help="Print complete request records")
    opt = cli.parse_args()
    sys.addaudithook(reject_network)
    result = asyncio.run(main())
    if opt.json:
        print(json.dumps(result, sort_keys=True, indent=2))
    else:
        for row in result["rows"]:
            print(
                f"{row['procedure']:10} approve={int(row['approve_create'])} invite={int(row['may_invite'])} "
                f"insert={len(row['calendar_calls'])} attendees={len(row['attendees'])} "
                f"guest updates={len(row['requested_guest_updates'])} policy={'pass' if row['matches_policy'] else 'fail'}"
            )
        print("Checks passed. No live events or messages.")
