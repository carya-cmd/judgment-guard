"""Plan a fixed list of questions for a trusted host, before learning any answer."""

from collections import Counter
from itertools import combinations

from .guard import require, token

__all__ = ["screen"]


def _names(values, limit):
    require(type(values) in (tuple, list) and len(values) <= limit)
    require(all(token(k) for k in values) and len(set(values)) == len(values))
    return tuple(values)


def screen(candidates, questions, *, facts, complete, history=(), minimum=2):
    """Retain a largest subset with no group smaller than minimum.

    Each candidate is a different possible person behind one known request.
    All facts are potential answers known to this audience in each possible
    case. No actual answer is accepted. History is mandatory in every view.
    Return sensitive diagnostics for the operator only. See docs/disclosure.md.
    """
    people = _names(candidates, 64)
    proposed = _names(questions, 10)
    prior = _names(history, 32)
    require(type(minimum) is int and 2 <= minimum <= 64)
    require(not set(proposed).intersection(prior))
    require(type(facts) is dict and type(complete) is bool)
    require(set(facts) <= set(people))
    columns = set(prior + proposed)
    missing = not complete or not people or len(facts) != len(people)
    for row in facts.values():
        require(type(row) is dict and set(row) <= columns)
        require(all(v is None or type(v) is bool for v in row.values()))
        if len(row) != len(columns) or None in row.values():
            missing = True
    if missing:
        return {
            "status": "unresolved",
            "keep": [],
            "hold": list(proposed),
            "before": None,
            "separate": None,
            "combined": None,
            "planned": None,
        }

    def inspect(selected):
        keys = prior + selected
        codes = [tuple(facts[person][k] for k in keys) for person in people]
        counts = Counter(codes)
        return {
            "minimum": min(counts.values()),
            "sizes": [counts[v] for v in codes],
        }

    before = inspect(())
    individual = {q: inspect((q,)) for q in proposed}
    combined = inspect(proposed)
    keep = ()
    chosen = None
    if before["minimum"] >= minimum:
        # Iteration order breaks ties independently of any true answer.
        for size in range(len(proposed), -1, -1):
            for subset in combinations(proposed, size):
                choice = inspect(subset)
                if choice["minimum"] >= minimum:
                    keep, chosen = subset, choice
                    break
            if chosen is not None:
                break
    if chosen is None:
        status = "prior_shortfall"
    elif len(keep) == len(proposed):
        status = "complete"
    elif keep:
        status = "reduced"
    else:
        status = "withhold"
    return {
        "status": status,
        "keep": list(keep),
        "hold": [k for k in proposed if k not in keep],
        "before": before,
        "separate": individual,
        "combined": combined,
        "planned": chosen,
    }
