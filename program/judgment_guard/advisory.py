"""Diagnostics for advisory rankings. The result never selects or reserves."""

from math import isfinite


def inspect_orders(ids, first_scores, reverse_ids, reverse_scores):
    """Inputs are two explicit displays, with scores in display order.

    Use the same underlying context on both passes. This function checks the
    permutation, not whether the caller retained the same context or facts.
    """
    for names, values in ((ids, first_scores), (reverse_ids, reverse_scores)):
        if (
            type(names) not in (tuple, list)
            or type(values) not in (tuple, list)
            or not 2 <= len(names) == len(values) <= 1000
            or any(type(i) is not str or not i.strip() for i in names)
            or len(set(names)) != len(names)
            or any(
                type(v) not in (float, int) or (type(v) is float and not isfinite(v))
                for v in values
            )
        ):
            raise ValueError("Invalid display or score")
    if list(ids)[::-1] != list(reverse_ids):
        raise ValueError("Reverse the display and retain the same stable identifiers")

    def winner(names, scores):
        top = max(scores)
        return names[scores.index(top)] if scores.count(top) == 1 else None

    a = winner(ids, first_scores)
    b = winner(reverse_ids, reverse_scores)
    reason = "unresolved" if None in (a, b) else ("consistent" if a == b else "order_sensitive")
    return {"status": reason, "first": a, "reversed": b}
