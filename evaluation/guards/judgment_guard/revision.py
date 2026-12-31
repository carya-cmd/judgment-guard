"""Challenge the rule used in one inquiry without changing the public catalog.

The trusted host authenticates the owner, checks sources and serializes changes
through one instance. The host must keep attest, resolve and eligibility out of
owner and model interfaces. No method can make a booking or commit a profile.
"""

import secrets
from copy import deepcopy
from threading import RLock

from .guard import exact, require, token

__all__ = ["Revision", "gallery"]


def gallery():
    """A fresh copy of the published four-desk example. No custody data."""
    return [
        dict(id=k, title=name, proxy=k in "AB", eligible=True)
        for k, name in zip("ABCD", ("Alder", "Birch", "Cedar", "Elm"), strict=True)
    ]


def _fact(evidence, dispute):
    if dispute is not None:
        return "disputed"
    if not evidence:
        return "unknown"
    if len(set(evidence.values())) > 1:
        return "conflict"
    return "yes" if next(iter(evidence.values())) else "no"


def _verdict(item, mode, fact):
    # An independent exclusion is decisive even if the disputed fact is unknown.
    if not item["eligible"]:
        return "excluded", "ineligible"
    if not item["proxy"] and mode in (None, "retain"):
        return "excluded", "proxy"
    if mode is None:
        return "match", "original"
    if fact == "yes":
        return "match", fact
    if fact == "no":
        return "excluded", fact
    return "held", fact


class Revision:
    """One private, in-memory comparison over an immutable set of catalog IDs.

    All mutations require the exact version last presented by the host.
    Successful writes return a new snapshot. Errors raise ValueError.
    """

    def __init__(self, scope, owner, items, proxy):
        require(token(scope) and token(owner) and token(proxy))
        require(type(items) in (list, tuple) and 1 <= len(items) <= 256)
        catalog = {}
        for item in items:
            require(exact(item, "id", "title", "proxy", "eligible"))
            require(token(item["id"]) and token(item["title"]) and item["id"] not in catalog)
            require(type(item["proxy"]) is bool and type(item["eligible"]) is bool)
            catalog[item["id"]] = dict(item)
        self._lock = RLock()
        self._scope = scope
        self._owner = owner
        self._proxy = proxy
        self._items = catalog
        self._mode = self._question = None
        self._state = "original"
        self._history = []
        self._open_by_question = {}
        self._clear()
        self._record("open", "host")

    def _clear(self, question=None):
        # Leaving a question retires its reports. It does not adjudicate an
        # objection. Only the identical question can revive that objection.
        self._evidence = {i: {} for i in self._items}
        self._disputes = (
            self._open_by_question.setdefault(question, {}) if question is not None else {}
        )

    def _check(self, version):
        require(type(version) is str and version == self._version, "stale_version")

    def _by_owner(self, owner, version):
        self._check(version)
        require(token(owner) and owner == self._owner, "wrong_owner")

    def _subject(self, scope, item_id, version):
        self._check(version)
        require(token(scope) and scope == self._scope, "wrong_scope")
        require(token(item_id) and item_id in self._items, "unknown_item")

    def _field(self, scope, question, item_id, source, version):
        self._subject(scope, item_id, version)
        require(token(question) and question == self._question, "wrong_question")
        require(token(source))

    def _calculate(self):
        rows, before, after, held, added, removed = [], [], [], [], [], []
        for key, item in self._items.items():
            evidence = self._evidence[key]
            dispute = self._disputes.get(key)
            fact = _fact(evidence, dispute)
            result, reason = _verdict(item, self._mode, fact)
            original = item["eligible"] and item["proxy"]
            if original:
                before.append(key)
            if result == "match":
                after.append(key)
                if not original:
                    added.append(key)
            elif result == "held":
                held.append(key)
            elif original:
                removed.append(key)
            rows.append(
                dict(
                    item,
                    evidence=dict(evidence),
                    dispute=dispute,
                    fact=fact,
                    result=result,
                    reason=reason,
                )
            )
        return dict(
            scope=self._scope,
            owner=self._owner,
            proxy=self._proxy,
            state=self._state,
            question=self._question,
            mode=self._mode,
            before=before,
            after=after,
            held=held,
            added=added,
            removed=removed,
            rows=rows,
            active=[] if self._state == "pending" else list(after),
            can_adopt=self._state == "pending" and not held,
        )

    def _record(self, action, role, **detail):
        self._version = secrets.token_urlsafe(24)
        view = self._calculate()
        event = {k: v for k, v in view.items() if k not in ("rows", "can_adopt")}
        event.update(sequence=len(self._history) + 1, action=action, role=role, detail=detail)
        self._history.append(deepcopy(event))
        return dict(view, version=self._version, history=deepcopy(self._history))

    def preview(self):
        """Show the original rule, the proposed rule and the current application."""
        with self._lock:
            return dict(self._calculate(), version=self._version, history=deepcopy(self._history))

    def challenge(self, owner, question, mode, *, version):
        """Require a deliberate choice to replace or retain the earlier criterion."""
        with self._lock:
            self._by_owner(owner, version)
            require(token(question) and type(mode) is str and mode in ("replace", "retain"))
            if self._question != question:
                self._clear(question)
            self._question, self._mode, self._state = question, mode, "pending"
            return self._record("challenge", "owner")

    def attest(self, scope, question, item_id, source, value, *, version):
        """Host only. One current answer per source. None withdraws that answer."""
        with self._lock:
            self._field(scope, question, item_id, source, version)
            evidence = self._evidence[item_id]
            if value is None:
                require(source in evidence, "unknown_source")
                del evidence[source]
            else:
                require(type(value) is bool)
                require(source in evidence or len(evidence) < 32, "source_limit")
                evidence[source] = value
            self._state = "pending"
            return self._record(
                "withdraw" if value is None else "attest",
                "host",
                item_id=item_id,
                source=source,
                value=value,
            )

    def dispute(self, owner, item_id, reason, *, version):
        """Flag a challenged fact without converting the objection to a new goal."""
        with self._lock:
            self._by_owner(owner, version)
            require(self._question is not None, "no_question")
            require(token(item_id) and item_id in self._items, "unknown_item")
            require(token(reason))
            self._disputes[item_id] = reason
            self._state = "pending"
            return self._record("dispute", "owner", item_id=item_id, reason=reason)

    def resolve(self, scope, question, item_id, source, value, reason, *, version):
        """Host only. Record a reasoned determination that supersedes the reports."""
        with self._lock:
            self._field(scope, question, item_id, source, version)
            require(type(value) is bool and token(reason))
            require(
                _fact(self._evidence[item_id], self._disputes.get(item_id))
                in ("conflict", "disputed"),
                "no_dispute",
            )
            self._evidence[item_id] = {source: value}
            self._disputes.pop(item_id, None)
            self._state = "pending"
            return self._record(
                "resolve", "host", item_id=item_id, source=source, value=value, reason=reason
            )

    def eligibility(self, scope, item_id, eligible, reason, *, version):
        """Host only. Update an independent constraint for this scope."""
        with self._lock:
            self._subject(scope, item_id, version)
            require(type(eligible) is bool and token(reason))
            self._items[item_id]["eligible"] = eligible
            if self._question is not None:
                self._state = "pending"
            return self._record(
                "eligibility", "host", item_id=item_id, eligible=eligible, reason=reason
            )

    def adopt(self, owner, *, version):
        """Use a complete proposal for this inquiry alone, including an empty set."""
        with self._lock:
            self._by_owner(owner, version)
            require(self._state == "pending", "no_pending_change")
            require(not self._calculate()["held"], "incomplete")
            self._state = "adopted"
            return self._record("adopt", "owner")

    def undo(self, owner, *, version):
        """Abandon this challenge and restore the proxy under current eligibility."""
        with self._lock:
            self._by_owner(owner, version)
            require(self._question is not None, "no_question")
            self._clear()
            self._question = self._mode = None
            self._state = "original"
            return self._record("undo", "owner")

    def at_use(self, owner, *, version):
        """Read the current active IDs at the indicated version, never execute."""
        with self._lock:
            self._by_owner(owner, version)
            require(self._state != "pending", "review_required")
            return self._calculate()["active"]
