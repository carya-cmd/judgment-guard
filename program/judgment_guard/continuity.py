"""One preparation plan for mutually exclusive future outcomes. No side effects."""

from itertools import combinations, product

from .guard import token

__all__ = ["plan"]


def _names(values, cap):
    if (
        type(values) not in (list, tuple)
        or len(values) > cap
        or any(not token(v) for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Expected a bounded list of distinct names")
    return tuple(sorted(values))


def _choices(groups, finishes):
    if type(groups) not in (list, tuple) or len(groups) > 64:
        raise ValueError("Supply at most 64 alternative preparations per list")
    choices = set()
    for group in groups:
        scope = _names(group, len(finishes))
        if not scope or not set(scope) <= finishes or scope in choices:
            raise ValueError("Duplicate, empty or out-of-scope preparation")
        choices.add(scope)
    return choices


def _candidates(options, slots):
    # Ascending setup count makes the first witness minimal among known offers.
    names = sorted((k for k in options if options[k]), reverse=True)
    ordered = {k: sorted(options[k], key=lambda scope: (-len(scope), scope)) for k in names}
    for n in range(1, min(slots, len(names)) + 1):
        for selection in combinations(names, n):
            providers = selection[::-1]
            for choices in product(*(ordered[k] for k in providers)):
                yield dict(zip(providers, choices))


def plan(finishes, offers, *, slots, excluded, one_exit=False, limit=50000):
    """Find one permitted advance setup for any one later finish.

    A provider can prepare once. Its agreed groups are alternative permissions,
    never cumulative. 'pending' groups enter only a separate possibility test.
    Pass excluded explicitly. See docs/continuity.md for the decision boundary.
    """
    wanted = set(_names(finishes, 32))
    if (
        not wanted
        or type(offers) is not dict
        or len(offers) > 64
        or any(not token(k) for k in offers)
    ):
        raise ValueError("Supply 1 to 32 finishes and a register of up to 64 providers")
    if (
        type(one_exit) is not bool
        or type(slots) is not int
        or slots < 0
        or type(limit) is not int
        or not 1 <= limit <= 1_000_000
    ):
        raise ValueError("Check slots, one_exit and search limit")
    removed = set(_names(excluded, 64))
    if not removed <= offers.keys():
        raise ValueError("Excluded provider must occur in the register")
    known, possible = {}, {}
    for provider, terms in offers.items():
        if provider in removed:
            continue
        if type(terms) is not dict or not {"agreed"} <= terms.keys() <= {"agreed", "pending"}:
            raise ValueError("Declare agreed preparations and optional pending ones")
        agreed = _choices(terms["agreed"], wanted)
        pending = _choices(terms.get("pending", []), wanted)
        if agreed & pending:
            raise ValueError("A preparation cannot be both pending and agreed")
        known[provider] = agreed
        possible[provider] = agreed | pending

    checked = 0

    def result(status, reason, witness=None):
        return {
            "status": status,
            "reason": reason,
            "checked": checked,
            "reservations": {k: list(v) for k, v in (witness or {}).items()},
            "slots_used": len(witness) if witness else None,
            "uncalled": len(witness) - 1 if witness else None,
        }

    for register in [known] if known == possible else [known, possible]:
        for witness in _candidates(register, slots):
            if checked == limit:
                return result("open", "search_limit")
            checked += 1
            # One later exit requires two distinct providers for each finish.
            if all(sum(f in scope for scope in witness.values()) > int(one_exit) for f in wanted):
                if register is known:
                    return result("ready", "confirmed_offers", witness)
                return result("open", "pending_permission")
    return result("blocked", "no_plan_in_register")
