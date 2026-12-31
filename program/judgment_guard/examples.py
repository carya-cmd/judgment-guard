"""What examples rule out before the visitor can name the missing distinction."""

from .guard import require, token


def contrast(proxy, judgments):
    """Check examples on an independently eligible roster.

    proxy maps each ID to its old Boolean inclusion. judgments is a partial map to
    the visitor's explicit desired inclusions. No unmentioned example is labeled.
    This never adopts a rule or asserts an item fact.
    """
    require(type(proxy) is dict and 1 <= len(proxy) <= 256)
    require(all(token(k) and type(v) is bool for k, v in proxy.items()))
    require(type(judgments) is dict and set(judgments) <= set(proxy))
    require(all(token(k) and type(v) is bool for k, v in judgments.items()))
    restore = [i for i in proxy if not proxy[i] and judgments.get(i) is True]
    remove = [i for i in proxy if proxy[i] and judgments.get(i) is False]
    collisions = []
    for old in (True, False):
        positive = [i for i in proxy if proxy[i] == old and judgments.get(i) is True]
        negative = [i for i in proxy if proxy[i] == old and judgments.get(i) is False]
        if positive and negative:
            collisions.append(dict(old=old, include=positive[0], exclude=negative[0]))
    return dict(
        restore=restore,
        remove=remove,
        collisions=collisions,
        narrowing_possible=not restore,
        old_label_sufficient_for_examples=not collisions,
        unjudged=[i for i in proxy if i not in judgments],
    )
