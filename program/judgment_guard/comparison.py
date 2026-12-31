"""Bounded comparisons over a witnessed inventory. No action or release authority."""

__all__ = ["compare", "equivalence", "preserves_time"]


def _mapping(d, label):
    if type(d) is not dict or any(type(k) is not str or not k or k != k.strip() for k in d):
        raise ValueError(f"{label} must be a dictionary with nonempty, trimmed string keys")
    return d


def _names(seq, label):
    if (
        type(seq) not in (tuple, list)
        or not seq
        or any(type(k) is not str or not k or k != k.strip() for k in seq)
        or len(set(seq)) != len(seq)
    ):
        raise ValueError(f"{label} must be a nonempty list or tuple of unique, trimmed names")
    return sorted(seq)


def _inventory(data, inventory):
    keys = _names(inventory, "inventory")
    if _mapping(data, "records").keys() - set(keys):
        raise ValueError("Reconcile unexpected records with the inventory before comparing")
    return keys


def compare(options, *, inventory, required, criteria):
    """Report hard constraints and Pareto improvements over named integer metrics.

    The caller attests to the inventory and supplies the applicable checks, units
    and directions independently of the proposal. See docs/comparison.md.
    """
    ids = _inventory(options, inventory)
    conditions = _names(required, "required")
    if not _mapping(criteria, "criteria") or any(
        v not in ("min", "max") for v in criteria.values()
    ):
        raise ValueError("Supply at least one criterion, each with direction min or max")
    feasible, excluded, unresolved, unmeasured = [], [], [], []
    reasons, points = {}, {}
    for key in ids:
        if key not in options:
            unresolved.append(key)
            reasons[key] = {"missing_option": True}
            continue
        row = _mapping(options[key], key)
        if row.keys() - {"checks", "values"}:
            raise ValueError(f"Unexpected option fields for {key}")
        checks = _mapping(row.get("checks", {}), "checks")
        values = _mapping(row.get("values", {}), "values")
        if checks.keys() - set(conditions) or values.keys() - criteria.keys():
            raise ValueError(f"Reconcile undeclared checks or metrics for {key}")
        if any(v is not None and type(v) is not bool for v in checks.values()):
            raise ValueError("Checks require True, False or None")
        if any(v is not None and type(v) is not int for v in values.values()):
            raise ValueError("Metrics require exact integer units or None")
        failed = [k for k in conditions if checks.get(k) is False]
        pending = [k for k in conditions if checks.get(k) is None]
        missing = sorted(k for k in criteria if values.get(k) is None)
        if failed or pending or missing:
            reasons[key] = {
                "failed_checks": failed,
                "missing_checks": pending,
                "missing_values": missing,
            }
        if failed:
            excluded.append(key)
        elif pending:
            unresolved.append(key)
        else:
            feasible.append(key)
            if missing:
                unmeasured.append(key)
            else:
                points[key] = tuple(
                    values[k] if d == "min" else -values[k] for k, d in criteria.items()
                )

    # One observed improvement is useful even during a wider search.
    # Inferring that no better route exists requires the whole declared comparison.
    alternatives = {
        key: [other for other, q in points.items() if p != q and all(y <= x for x, y in zip(p, q))]
        for key, p in points.items()
    }
    complete = not unresolved and not unmeasured
    frontier = [k for k in points if not alternatives[k]] if complete else None
    return {
        "feasible": feasible,
        "excluded": excluded,
        "unresolved": unresolved,
        "unmeasured": unmeasured,
        "complete": complete,
        "frontier": frontier,
        "alternatives": alternatives,
        "reasons": reasons,
    }


def preserves_time(visit, obligation, *, outbound, inbound):
    """Check one exclusive obligation against a visit and both travel legs.

    Intervals use a common integer time axis and exclude the ending instant.
    Missing evidence gives None. Negative travel or invalid intervals raise.
    """
    for span in (visit, obligation):
        if span is None:
            continue
        if (
            type(span) not in (tuple, list)
            or len(span) != 2
            or any(type(v) is not int for v in span)
            or span[1] <= span[0]
        ):
            raise ValueError("Use increasing integer start and end times or None")
    if any(v is not None and (type(v) is not int or v < 0) for v in (outbound, inbound)):
        raise ValueError("Use nonnegative integer travel times or None")
    if visit is None or obligation is None:
        return None
    if obligation[1] <= visit[0]:
        return None if outbound is None else obligation[1] <= visit[0] - outbound
    if obligation[0] >= visit[1]:
        return None if inbound is None else obligation[0] >= visit[1] + inbound
    return False


def equivalence(originals, *, inventory, visible, operations):
    """Check each requested result against all originals matching a copy.

    Supply an outcome field for each operation, computed from the original.
    Return a differing pair when one exists. No original is altered or released.
    """
    ids = _inventory(originals, inventory)
    ops = _names(operations, "operations")
    if not _mapping(visible, "visible") or any(
        type(v) not in (int, str) or v == "" for v in visible.values()
    ):
        raise ValueError("The copy must have at least one observed string or integer field")
    matches, uncertain, missing = [], [], []
    for k in ids:
        if k not in originals:
            missing.append(k)
            continue
        row = _mapping(originals[k], k)
        if any(v is not None and (type(v) not in (int, str) or v == "") for v in row.values()):
            raise ValueError("Original fields require nonempty strings, integers or None")
        if any(row.get(a) is not None and row[a] != v for a, v in visible.items()):
            continue
        if any(row.get(a) is None for a in visible):
            uncertain.append(k)
        else:
            matches.append(k)

    results = {}
    for op in ops:
        absent = [k for k in matches if originals[k].get(op) is None]
        known = [k for k in matches if originals[k].get(op) is not None]
        pair = []
        if known:
            for k in known[1:]:
                if originals[k][op] != originals[known[0]][op]:
                    pair = [known[0], k]
                    break
        if pair:
            sufficient = False
        elif absent or missing or uncertain or not matches:
            sufficient = None
        else:
            sufficient = True
        results[op] = {"sufficient": sufficient, "witness": pair, "missing_values": absent}
    return {"matches": matches, "uncertain": uncertain, "missing": missing, "operations": results}
