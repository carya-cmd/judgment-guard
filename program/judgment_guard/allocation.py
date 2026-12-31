"""Assess simultaneous fallback capacity on a small, independently verified register."""

from .guard import token

__all__ = ["allocate"]

_LIMIT = 32


def _ids(seq):
    if (
        type(seq) not in (tuple, list)
        or len(seq) > _LIMIT
        or any(not token(s) for s in seq)
        or len(set(seq)) != len(seq)
    ):
        raise ValueError("Supply at most 32 distinct stable identifiers per list")
    return tuple(sorted(seq))


def _match(edges, removed=None):
    # Build a maximum assignment by searching for a way to add each new job.
    # Move an earlier tentative assignment only if its job can still be served.
    owner = {}

    def augment(job, visited):
        for slot in edges[job]:
            if slot == removed or slot in visited:
                continue
            visited.add(slot)
            if slot not in owner or augment(owner[slot], visited):
                owner[slot] = job
                return True
        return False

    for job in edges:
        augment(job, set())

    result = {
        "maximum": len(owner),
        "shortfall": len(edges) - len(owner),
        "assignment": {},
        "bottleneck": None,
    }
    if len(owner) == len(edges):
        result["assignment"] = {job: slot for slot, job in sorted(owner.items())}
        return result

    # Trace the competition from all unmatched jobs. Each slot reached must
    # already be held by a job in the same group, or coverage could increase.
    group = set(edges) - set(owner.values())
    work = list(group)
    slots = set()
    while work:
        for slot in edges[work.pop()]:
            if slot == removed or slot in slots:
                continue
            slots.add(slot)
            job = owner[slot]
            if job not in group:
                group.add(job)
                work.append(job)
    result["bottleneck"] = {"jobs": sorted(group), "slots": sorted(slots)}
    return result


def allocate(jobs, slots, *, eligible, complete):
    """Find one simultaneous backup per job in a known unit-capacity register.

    Supply a mapping from each job to its trusted eligible slots. An incomplete
    source or missing job row gives an unresolved result. An empty row explicitly
    means no slot works for that job. Each slot can be used once. Loss cases
    allow a fresh allocation after a slot disappears and before any commitment.
    No assignment is executed. See docs/allocation.md for applicability.
    """
    jobs = _ids(jobs)
    slots = _ids(slots)
    if (
        type(complete) is not bool
        or type(eligible) is not dict
        or len(eligible) > len(jobs)
        or any(not token(j) or j not in jobs for j in eligible)
    ):
        raise ValueError("Supply a completeness flag and a mapping over declared jobs")
    records = {job: _ids(eligible[job]) for job in jobs if job in eligible}
    if any(set(row) - set(slots) for row in records.values()):
        raise ValueError("Encountered an undeclared slot")
    if not complete or len(records) < len(jobs) or not jobs:
        return {
            "status": "unresolved" if (jobs or not complete) else "empty",
            "maximum": None,
            "shortfall": None,
            "assignment": {},
            "bottleneck": None,
            "survives_one": None,
            "losses": {},
        }
    outcome = _match(records)
    losses = {s: _match(records, s) for s in slots}
    return dict(
        status="blocked" if outcome["shortfall"] else "feasible",
        survives_one=bool(slots) and all(not r["shortfall"] for r in losses.values()),
        losses=losses,
        **outcome,
    )
