"""Two alternatives for one visit. Only a human can confirm via the editor."""

import datetime
import sys
import time

from judgment_guard import Guard
from judgment_guard.comparison import preserves_time


def prepare(path):
    g = Guard(path)
    day = (datetime.datetime.now(datetime.UTC).date() + datetime.timedelta(days=1)).isoformat()
    g.register("visit", "Sam", "Design studio", day, required=["joint_shift"])
    options = [
        {
            "id": "blue",
            "label": "Blue Room",
            "start": 540,
            "travel": 45,
            "available": True,
            "provider": "Studio North",
            "work": "Portfolio review",
        },
        {
            "id": "green",
            "label": "Green Room",
            "start": 600,
            "travel": 15,
            "available": True,
            "provider": "Studio South",
            "work": "Portfolio review",
        },
    ]
    # Demonstration inputs only. In a pilot the two adapters read distinct
    # current sources and verify the same case, scope, IDs and catalog revision.
    deadline = int(time.time()) + 4 * 3600
    for channel, source in [("catalog", "desk"), ("witness", "site_roster")]:
        g.feed("visit", channel, version=1, origin=source, until=deadline, records=options)
    grants = []
    for item in options:
        start = item["start"]
        available = preserves_time(
            (start, start + 30), (480, 525), outbound=item["travel"], inbound=item["travel"]
        )
        grants.append(
            {
                "id": item["id"],
                "provider": item["provider"],
                "work": item["work"],
                "reply": "yes",
                "checks": {"joint_shift": available},
            }
        )
    g.feed(
        "visit",
        "authority",
        version=1,
        catalog_version=1,
        origin="duty_desk",
        until=deadline,
        records=grants,
        enabled=True,
    )
    g.observe("visit", "blue")  # No owner action. It cannot clear a joint condition.
    return g.owner("visit", "Sam", {"op": "view"})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Provide the path for a new example database")
    print(prepare(sys.argv[1]))
