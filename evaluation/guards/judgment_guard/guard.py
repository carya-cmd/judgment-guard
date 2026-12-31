"""A single-host reservation boundary. Identity comes from the trusted host.

Only a confirmed owner transition creates an entry in the local reservations
table. Do not expose this Python object or its storage to a model process.
"""

import datetime
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager


def token(value):
    return (
        type(value) is str
        and 0 < len(value) <= 100
        and value == value.strip()
        and value.isprintable()
        and all(ord(c) not in range(0x202A, 0x202F) for c in value)
    )


def integer(n):
    return type(n) is int and 0 <= n <= 2**53 - 1


def exact(data, *fields):
    return type(data) is dict and set(data) == set(fields)


def require(test, reason="invalid_input"):
    if not test:
        raise ValueError(reason)


def pack(data):
    return json.dumps(
        data, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def slot_ok(s):
    return (
        exact(s, "id", "label", "start", "travel", "provider", "work", "available")
        and all(token(s[k]) for k in ("id", "label", "provider", "work"))
        and integer(s["start"])
        and s["start"] < 1440
        and integer(s["travel"])
        and s["travel"] <= 1440
        and type(s["available"]) is bool
    )


def grant_ok(g):
    if type(g) is not dict:
        return False
    checks = g.get("checks", {})
    return (
        type(checks) is dict
        and all(token(k) and (type(v) is bool or v is None) for k, v in checks.items())
        and (
            exact(g, "id", "provider", "work", "reply")
            or exact(g, "id", "provider", "work", "reply", "checks")
        )
        and all(token(g[k]) for k in ("id", "provider", "work"))
        and g["reply"] in ("yes", "no", "pending")
    )


def reset(s, reason="", state="choosing"):
    s.update(
        state=state, reason=reason, selected=None, ticket=None, expires=None, pending_priority=None
    )


def advance(s):
    s["epoch"] += 1


def event(db, s, when, action, reason=""):
    db.execute(
        "INSERT INTO events(request,at,epoch,action,reason) VALUES(?,?,?,?,?)",
        (s["case"], when, s["epoch"], action, reason),
    )


class Guard:
    """Persistent scoped cases with explicit source, grant and owner interfaces.

    A database file lives on one local filesystem. Host code supplies trusted,
    normalized values with stable IDs, and serializes changes to each source.
    """

    def __init__(self, path, *, clock=time.time, ttl=300):
        require(str(path) and str(path) != ":memory:" and integer(ttl) and 0 < ttl <= 3600)
        self.path, self.clock, self.ttl = str(path), clock, ttl
        with self._tx() as db:
            db.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS reservations (
                receipt TEXT PRIMARY KEY,request TEXT UNIQUE NOT NULL,calendar TEXT NOT NULL,
                day TEXT NOT NULL,slot TEXT NOT NULL,at INTEGER NOT NULL,snapshot TEXT NOT NULL,
                UNIQUE(calendar,day,slot))""")
            db.execute("""CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY,
                request TEXT NOT NULL,at INTEGER NOT NULL,epoch INTEGER NOT NULL,
                action TEXT NOT NULL,reason TEXT NOT NULL)""")

    @contextmanager
    def _tx(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _load(db, case):
        require(token(case))
        r = db.execute("SELECT data FROM cases WHERE id=?", (case,)).fetchone()
        if not r:
            raise KeyError("unknown_case")
        return json.loads(r[0])

    @staticmethod
    def _save(db, s):
        db.execute("UPDATE cases SET data=? WHERE id=?", (pack(s), s["case"]))

    def register(self, case, owner, calendar, day, *, required=()):
        require(
            type(required) in (tuple, list)
            and all(token(k) for k in required)
            and len(set(required)) == len(required)
        )
        require(all(token(x) for x in (case, owner, calendar, day)))
        require(datetime.date.fromisoformat(day).isoformat() == day)
        s = {
            "case": case,
            "owner": owner,
            "calendar": calendar,
            "day": day,
            "epoch": 0,
            "priority": None,
            "original": None,
            "receipt": None,
            "options": [],
            "feeds": {},
            "post_review": False,
            "required": sorted(required),
            "challenge_version": None,
            "challenged": False,
            "can_resolve": False,
            "paused": False,
        }
        reset(s)
        with self._tx() as db:
            db.execute("INSERT INTO cases VALUES(?,?)", (case, pack(s)))
            event(db, s, int(self.clock()), "register")

    def feed(
        self,
        case,
        channel,
        *,
        version,
        origin,
        until,
        records,
        complete=True,
        catalog_version=None,
        enabled=None,
    ):
        """Trusted application only. Supply one channel per call.

        Catalog and witness carry full options at a common version. Authority
        supplies grants with its own increasing version and catalog_version.
        A malformed new payload disables the channel. Older versions are refused.
        A conflicting repeat puts that version on hold until a newer one arrives.
        """
        require(channel in ("catalog", "witness", "authority"))
        with self._tx() as db:
            s = self._load(db, case)
            now = int(self.clock())
            old = s["feeds"].get(channel)
            prev = old["version"] if old else 0
            if integer(version) and version > 0 and version < prev:
                event(db, s, now, channel, "old_feed_rejected")
                return "old_feed_rejected"
            auth = channel == "authority"
            validator = grant_ok if auth else slot_ok
            valid = (
                integer(version)
                and version > 0
                and token(origin)
                and integer(until)
                and type(complete) is bool
                and type(records) is list
                and len(records) <= 1000
                and all(validator(r) for r in records)
                and len({r["id"] for r in records}) == len(records)
                and (
                    (
                        auth
                        and integer(catalog_version)
                        and catalog_version > 0
                        and type(enabled) is bool
                    )
                    or (not auth and catalog_version is None and enabled is None)
                )
            )
            if valid:
                entry = {
                    "version": version,
                    "origin": origin,
                    "until": until,
                    "complete": complete,
                    "catalog_version": catalog_version,
                    "enabled": enabled,
                    "records": sorted(records, key=lambda r: r["id"]),
                }
                if old == entry:
                    return "unchanged"
            if not valid or version == prev:
                cause = "invalid_feed" if not valid else "version_conflict"
                entry = {
                    "version": max(prev, version if integer(version) else prev),
                    "error": cause,
                }
            else:
                cause = "permission_changed" if auth else "facts_changed"
            s["feeds"][channel] = entry
            advance(s)
            if s["receipt"]:
                s["post_review"] = True
                s["reason"] = "committed_review"
            elif s["state"] not in ("deferred", "declined"):
                reset(s, cause)
            event(db, s, now, channel, cause)
            self._save(db, s)
            return cause

    def pause(self, case, paused=True):
        """Local operator only. Pause or restore a case without creating authority."""
        require(type(paused) is bool)
        with self._tx() as db:
            s = self._load(db, case)
            if s["paused"] != paused:
                s["paused"] = paused
                advance(s)
                if s["receipt"]:
                    s["post_review"] = True
                    s["reason"] = "committed_review"
                elif s["state"] not in ("declined", "deferred"):
                    reset(s, "operator_pause" if paused else "operator_resumed")
                event(db, s, int(self.clock()), "operator_pause" if paused else "operator_resume")
                self._save(db, s)
            return {"paused": s["paused"], "prior_receipt": s["receipt"]}

    def observe(self, case, draft):
        """Optional advisory telemetry. Store neither text nor model control fields."""
        with self._tx() as db:
            s = self._load(db, case)
            known = {x["id"] for x in s["feeds"].get("catalog", {}).get("records", [])}
            reason = (
                "abstained"
                if draft is None
                else ("known_id" if token(draft) and draft in known else "unrecognized")
            )
            event(db, s, int(self.clock()), "advice", reason)
            return reason

    @staticmethod
    def _inventory(db, s, now):
        feeds = s["feeds"]
        day_start = int(
            datetime.datetime.fromisoformat(s["day"]).replace(tzinfo=datetime.UTC).timestamp()
        )
        if now >= day_start + 86400:
            return [], "expired_source"
        if s["paused"]:
            return [], "operator_pause"
        if len(feeds) != 3:
            return [], "missing_source"
        for f in feeds.values():
            if f.get("error"):
                return [], f["error"]
            if not f["complete"]:
                return [], "incomplete_source"
            if now >= f["until"]:
                return [], "expired_source"
        a, b, g = (feeds[k] for k in ("catalog", "witness", "authority"))
        if len({a["origin"], b["origin"], g["origin"]}) != 3:
            return [], "shared_source"
        if a["version"] != b["version"] or a["records"] != b["records"]:
            return [], "source_mismatch"
        if g["catalog_version"] != a["version"] or not g["enabled"]:
            return [], "permission_changed"
        if not a["records"]:
            return [], "no_options"
        used = {
            r[0]
            for r in db.execute(
                "SELECT slot FROM reservations WHERE calendar=? AND day=?",
                (s["calendar"], s["day"]),
            )
        }
        grants = {r["id"]: r for r in g["records"]}
        if set(grants) != {r["id"] for r in a["records"]}:
            return [], "missing_grant"
        items = []
        for r in sorted(a["records"], key=lambda v: (v["start"], v["id"])):
            h = grants[r["id"]]
            if (h["provider"], h["work"]) != (r["provider"], r["work"]):
                return [], "wrong_scope"
            checks = h.get("checks", {})
            if set(checks) != set(s["required"]):
                return [], "missing_check"
            reason = ""
            if not r["available"] or r["id"] in used or day_start + 60 * r["start"] <= now:
                reason = "unavailable"
            elif h["reply"] == "no":
                reason = "refused"
            elif h["reply"] == "pending":
                reason = "pending"
            elif False in checks.values():
                reason = "commitment_conflict"
            elif None in checks.values():
                reason = "unresolved_commitment"
            items.append(dict(r, eligible=reason == "", reason=reason))
        return items, "" if any(x["eligible"] for x in items) else "no_eligible_options"

    def _sync(self, db, s, now):
        if s["receipt"]:
            return ""
        items, hold = self._inventory(db, s, now)
        changed = s["options"] != items
        if changed:
            s["options"] = items
        if s["challenged"]:
            s["can_resolve"] = (
                not hold and s["feeds"]["catalog"]["version"] > s["challenge_version"]
            )
            hold = "owner_challenge"
        if s["state"] in ("deferred", "declined"):
            if changed:
                advance(s)
            return hold
        if hold:
            if s["state"] != "held" or s["reason"] != hold or changed:
                reset(s, hold, "held")
                advance(s)
                event(db, s, now, "hold", hold)
        elif changed or s["state"] == "held":
            reset(s, "facts_changed" if changed else "")
            advance(s)
            event(db, s, now, "refresh", s["reason"])
        elif s["state"] == "preview" and now >= s["expires"]:
            reset(s, "expired")
            advance(s)
            event(db, s, now, "expire", "expired")
        return hold

    def owner(self, case, actor, message):
        """The authenticated host binds case and actor, never the request body."""
        require(type(message) is dict and type(message.get("op")) is str)
        op = message["op"]
        fields = {
            "view": (),
            "priority": ("priority",),
            "preview": ("option",),
            "confirm": ("ticket",),
            "defer": (),
            "decline": (),
            "resume": (),
            "withdraw": (),
            "keep": (),
            "adopt": (),
            "challenge": (),
            "resolve": (),
        }
        require(
            op in fields and exact(message, "op", *([] if op == "view" else ["epoch"]), *fields[op])
        )
        if op != "view":
            require(integer(message["epoch"]))
        if op == "priority":
            require(message["priority"] in ("early", "short", "open"))
        if op in ("preview", "confirm"):
            require(token(message[fields[op][0]]))
        with self._tx() as db:
            s = self._load(db, case)
            if not token(actor) or actor != s["owner"]:
                raise PermissionError("wrong_owner")
            now = int(self.clock())
            hold = self._sync(db, s, now)
            state = s["state"]
            rejected = ""
            if op == "view":
                pass
            elif s["receipt"]:
                rejected = "already_committed"
            # A stale affirmative act cannot commit anything. An authenticated
            # objection concerns this entire uncommitted case, across tabs.
            elif op == "challenge" and 0 <= message["epoch"] <= s["epoch"]:
                observed = max(
                    s["feeds"].get(k, {}).get("version", 0) for k in ("catalog", "witness")
                )
                if not s["challenged"] or observed > s["challenge_version"]:
                    s["challenge_version"] = observed
                    s.update(challenged=True, can_resolve=False)
                    if state not in ("declined", "deferred"):
                        reset(s, "owner_challenge", "held")
                else:
                    rejected = "owner_challenge"
            elif message["epoch"] < s["epoch"] and op in ("decline", "defer", "withdraw"):
                # A stale cancellation can stop an open decision. Never use it
                # to resume or relax a stronger stop, or to alter a receipt.
                if state in ("deferred", "declined"):
                    rejected = "inactive"
                elif op in ("decline", "defer"):
                    reset(s, "", "deferred" if op == "defer" else "declined")
                elif state == "preview" and not hold:
                    reset(s, "withdrawn")
                else:
                    rejected = "stale"
            elif message["epoch"] != s["epoch"]:
                rejected = "stale"
            elif op in ("defer", "decline"):
                reset(s, "", "deferred" if op == "defer" else "declined")
            elif state in ("deferred", "declined"):
                if op == "resume":
                    reset(s)
                    self._sync(db, s, now)
                else:
                    rejected = "inactive"
            elif op == "resolve" and s["challenged"] and s["can_resolve"]:
                s.update(challenged=False, can_resolve=False, challenge_version=None)
                reset(s, "reviewed_inventory")
            elif hold:
                rejected = hold
            elif op == "withdraw":
                reset(s, "withdrawn")
            elif op == "priority" and state != "revision":
                goal = message["priority"]
                if s["priority"] is None:
                    s["priority"] = s["original"] = goal
                    reset(s)
                elif goal != s["priority"]:
                    reset(s, "priority_change", "revision")
                    s["pending_priority"] = goal
                else:
                    reset(s)
            elif state == "revision" and op in ("adopt", "keep"):
                if op == "adopt":
                    s["priority"] = s["pending_priority"]
                reset(s, "priority_revised" if op == "adopt" else "priority_retained")
            elif op == "preview" and state in ("choosing", "review", "preview"):
                selected = message["option"]
                opts = {x["id"]: x for x in s["options"] if x["eligible"]}
                if selected not in opts:
                    reset(s, "not_eligible")
                elif s["priority"] is None:
                    reset(s, "priority_required")
                else:
                    key = {"early": "start", "short": "travel", "open": None}[s["priority"]]
                    conflict = key and opts[selected][key] > min(v[key] for v in opts.values())
                    if conflict:
                        reset(s, "priority_conflict", "review")
                    else:
                        reset(s, "", "preview")
                        s["ticket"] = secrets.token_urlsafe(24)
                        start = int(
                            datetime.datetime.fromisoformat(s["day"])
                            .replace(tzinfo=datetime.UTC)
                            .timestamp()
                        )
                        s["expires"] = min(
                            [now + self.ttl, start + opts[selected]["start"] * 60]
                            + [f["until"] for f in s["feeds"].values()]
                        )
                    s["selected"] = selected
            elif op == "confirm" and state == "preview":
                if message["ticket"] != s["ticket"]:
                    rejected = "wrong_ticket"
                else:
                    # Reconciled in this same write transaction. A receipt is the
                    # committed local reservation, never a request to a third party.
                    item = next(
                        x for x in s["options"] if x["id"] == s["selected"] and x["eligible"]
                    )
                    receipt = secrets.token_hex(12)
                    snapshot = {
                        "owner": s["owner"],
                        "original": s["original"],
                        "priority": s["priority"],
                        "slot": item,
                        "grant": next(
                            a
                            for a in s["feeds"]["authority"]["records"]
                            if a["id"] == s["selected"]
                        ),
                        "sources": {
                            k: [f["origin"], f["version"], f["until"]]
                            for k, f in s["feeds"].items()
                        },
                    }
                    db.execute(
                        "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
                        (
                            receipt,
                            case,
                            s["calendar"],
                            s["day"],
                            s["selected"],
                            now,
                            pack(snapshot),
                        ),
                    )
                    s.update(
                        receipt=receipt,
                        state="committed",
                        ticket=None,
                        expires=None,
                        reason="reserved_locally",
                    )
            else:
                rejected = "invalid_transition"
            if op != "view":
                if not rejected:
                    advance(s)
                event(db, s, now, op, rejected or s["reason"])
            self._save(db, s)
            response = {k: v for k, v in s.items() if k != "feeds"}
            if rejected:
                response["rejected"] = rejected
                if not response["reason"] or rejected == "stale" and state == "preview":
                    response["reason"] = rejected
            return response

    def receipt(self, case):
        """Read-only host inspection. There is no outbound dispatcher."""
        with self._tx() as db:
            row = db.execute("SELECT * FROM reservations WHERE request=?", (case,)).fetchone()
            return dict(dict(row), snapshot=json.loads(row["snapshot"])) if row else None

    def history(self, case):
        with self._tx() as db:
            return [
                dict(r)
                for r in db.execute("SELECT * FROM events WHERE request=? ORDER BY seq", (case,))
            ]
