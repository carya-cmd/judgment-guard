"""Offer voluntary help only after an independent local assignment.

The host authenticates the person and the authorities supplying the reserve.
This module never dispatches messages or substitutes the volunteer for a
provider. "protected" means an active local assignment, never delivery.
"""

import json
import secrets
import sqlite3
import time
from contextlib import contextmanager

from .guard import exact, integer, pack, require, token

__all__ = ["Refusal"]


class _GroupHold(Exception):
    """Unwind the entire transaction before returning a hold to the host."""


class Refusal:
    """A trusted single-host register. Use an immutable case ID per opportunity."""

    def __init__(self, path, *, clock=time.time):
        require(str(path) and str(path) != ":memory:" and callable(clock))
        self.path, self.clock = str(path), clock
        with self._tx() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS relief_cases (
                id TEXT PRIMARY KEY, data TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS relief_assignments (
                receipt TEXT PRIMARY KEY, request TEXT NOT NULL REFERENCES relief_cases(id),
                slot TEXT UNIQUE NOT NULL, provider TEXT NOT NULL, deadline INTEGER NOT NULL,
                version INTEGER NOT NULL, issued INTEGER NOT NULL, evidence TEXT NOT NULL,
                revoked INTEGER, UNIQUE(request, version))""")
            db.execute("""CREATE INDEX IF NOT EXISTS relief_capacity
                ON relief_assignments(provider,deadline)""")
            db.execute("""CREATE TABLE IF NOT EXISTS relief_events (
                seq INTEGER PRIMARY KEY, request TEXT NOT NULL REFERENCES relief_cases(id),
                epoch INTEGER NOT NULL, at INTEGER NOT NULL, action TEXT NOT NULL,
                state TEXT NOT NULL, version INTEGER NOT NULL, receipt TEXT,
                UNIQUE(request,epoch))""")

    @contextmanager
    def _tx(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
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
    def _save(db, s, now, op):
        s["epoch"] += 1
        db.execute("UPDATE relief_cases SET data=? WHERE id=?", (pack(s), s["case"]))
        db.execute(
            """INSERT INTO relief_events(request,epoch,at,action,state,version,receipt)
                    VALUES(?,?,?,?,?,?,?)""",
            (s["case"], s["epoch"], now, op, s["state"], s["version"], s["receipt"]),
        )
        return s

    @staticmethod
    def _clear(s, reason):
        # Never convert a previous Yes into a request to rescue a failed plan.
        if s["answer"] == "yes":
            s["answer"] = "none"
        s.update(
            protected=False,
            receipt=None,
            ready=None,
            through=None,
            slot=None,
            provider=None,
            reason=reason,
            state={"no": "declined", "withdraw": "withdrawn"}.get(s["answer"], "gap"),
        )

    @contextmanager
    def _case(self, case):
        require(token(case))
        with self._tx() as db:
            row = db.execute("SELECT data FROM relief_cases WHERE id=?", (case,)).fetchone()
            if row is None:
                raise KeyError("unknown_case")
            s = json.loads(row["data"])
            now = int(self.clock())
            require(integer(now), "bad_time")
            if s["state"] != "closed" and now >= s["deadline"]:
                self._clear(s, "deadline_reached")
                s["state"] = "closed"
                self._save(db, s, now, "close")
            yield db, s, now

    @staticmethod
    def _reject(s, epoch):
        require(epoch is None or integer(epoch))
        if s["state"] == "closed":
            return "closed"
        if epoch is not None and epoch != s["epoch"]:
            return "stale"
        return None

    def register(self, case, volunteer, beneficiary, work, deadline):
        """The host binds one volunteer and one beneficiary to a named task."""
        require(all(token(k) for k in (case, volunteer, beneficiary, work)))
        require(volunteer != beneficiary, "same_person")
        with self._tx() as db:
            now = int(self.clock())
            require(integer(now) and integer(deadline) and now < deadline, "invalid_deadline")
            s = {
                "case": case,
                "volunteer": volunteer,
                "beneficiary": beneficiary,
                "work": work,
                "deadline": deadline,
                "epoch": 0,
                "version": 0,
                "answer": "none",
            }
            self._clear(s, "no_cover")
            db.execute("INSERT INTO relief_cases(id,data) VALUES(?,?)", (case, pack(s)))
            return self._save(db, s, now, "register")

    def view(self, case):
        """Trusted case view. Expose only necessary fields in a receiving application."""
        with self._case(case) as (_, s, _now):
            return s

    def reserve(
        self,
        case,
        *,
        version,
        slot,
        provider,
        work,
        ready,
        through,
        authorized,
        agreed,
        accepted,
        unencumbered,
        epoch=None,
    ):
        """Commit one independent, non-conditional standby assignment before invitation.

        Inputs are supplied by the trusted host. This creates an assignment, never
        an amendment. Revoke a live assignment before attempting a replacement.
        """
        require(integer(version) and version > 0, "invalid_version")
        with self._case(case) as (db, s, now):
            return self._reserve(
                db,
                s,
                now,
                version=version,
                slot=slot,
                provider=provider,
                work=work,
                ready=ready,
                through=through,
                authorized=authorized,
                agreed=agreed,
                accepted=accepted,
                unencumbered=unencumbered,
                epoch=epoch,
            )

    def reserve_all(self, jobs, offers):
        """Reserve every declared case together, without opening invitations.

        Supply 1 to 32 distinct case IDs and a complete dictionary keyed by those
        IDs. Each value supplies all reserve keywords, including a current epoch.
        The host attests to fresh terms per case and to completeness of the set.
        """

        def held(code, case=None):
            return {"status": "held", "code": code, "case": case, "cases": {}}

        if (
            type(jobs) not in (tuple, list)
            or not 1 <= len(jobs) <= 32
            or not all(token(k) for k in jobs)
            or len(set(jobs)) != len(jobs)
            or not exact(offers, *jobs)
        ):
            return held("incomplete_group")
        cases = {}
        group = sorted(jobs)
        try:
            with self._tx() as db:
                now = int(self.clock())
                require(integer(now), "bad_time")
                for case in group:
                    row = db.execute("SELECT data FROM relief_cases WHERE id=?", (case,)).fetchone()
                    if row is None:
                        raise _GroupHold("unknown_case", case)
                    cases[case] = json.loads(row["data"])
                volunteers = {s["volunteer"] for s in cases.values()}
                for case, s in cases.items():
                    offer = offers[case]
                    if type(offer) is not dict:
                        raise _GroupHold("missing_evidence", case)
                    offer = offer.copy()
                    if not exact(
                        offer,
                        "version",
                        "slot",
                        "provider",
                        "work",
                        "ready",
                        "through",
                        "authorized",
                        "agreed",
                        "accepted",
                        "unencumbered",
                        "epoch",
                    ) or not integer(offer["epoch"]):
                        raise _GroupHold("missing_evidence", case)
                    if not integer(offer["version"]) or offer["version"] < 1:
                        raise _GroupHold("invalid_version", case)
                    if now >= s["deadline"]:
                        raise _GroupHold("closed", case)
                    if token(offer["provider"]) and offer["provider"] in volunteers:
                        raise _GroupHold("dependent_provider", case)
                    result = self._reserve(db, s, now, **offer)
                    if "rejected" in result or not result["protected"]:
                        raise _GroupHold(result.get("rejected", result["reason"]), case)

                # Do not commit if a slow batch ran past a cutoff.
                end = int(self.clock())
                require(integer(end) and end >= now, "bad_time")
                for case, s in cases.items():
                    if end >= s["deadline"]:
                        raise _GroupHold("closed", case)
                    if end > s["ready"]:
                        raise _GroupHold("past_ready", case)
        except _GroupHold as stop:
            return held(*stop.args)
        return {"status": "reserved", "code": "", "case": None, "cases": cases}

    def _reserve(
        self,
        db,
        s,
        now,
        *,
        version,
        slot,
        provider,
        work,
        ready,
        through,
        authorized,
        agreed,
        accepted,
        unencumbered,
        epoch,
    ):
        case = s["case"]
        rejection = self._reject(s, epoch)
        if rejection:
            return dict(s, rejected=rejection)
        if version <= s["version"]:
            return dict(s, rejected="stale_version")
        if s["protected"]:
            return dict(s, rejected="already_covered")
        s["version"] = version
        facts = {
            "authorized": authorized,
            "agreed": agreed,
            "accepted": accepted,
            "unencumbered": unencumbered,
        }
        # The precise negative grounds stay at the trusted evidence source.
        reason = None
        if not all(token(v) for v in (slot, provider, work)) or not all(
            integer(v) for v in (ready, through)
        ):
            reason = "missing_evidence"
        elif provider in (s["volunteer"], s["beneficiary"]):
            reason = "dependent_provider"
        elif work != s["work"]:
            reason = "wrong_scope"
        elif ready < now:
            reason = "past_ready"
        elif ready > s["deadline"]:
            reason = "late"
        elif through < s["deadline"]:
            reason = "short_cover"
        elif any(type(v) is not bool for v in facts.values()):
            reason = "missing_evidence"
        elif not all(facts.values()):
            reason = "terms_not_met"
        elif db.execute("SELECT 1 FROM relief_assignments WHERE slot=?", (slot,)).fetchone():
            reason = "slot_used"
        elif db.execute(
            """SELECT 1 FROM relief_assignments
            WHERE provider=? AND deadline>?""",
            (provider, now),
        ).fetchone():
            reason = "provider_busy"
        if reason:
            # A failed reserve is an observed gap. It consumes the offer version.
            self._clear(s, reason)
            return self._save(db, s, now, "reserve")
        receipt = secrets.token_hex(16)
        proof = dict(
            facts,
            case=case,
            work=work,
            provider=provider,
            beneficiary=s["beneficiary"],
            deadline=s["deadline"],
            ready=ready,
            through=through,
            slot=slot,
            version=version,
        )
        db.execute(
            """INSERT INTO relief_assignments
           (receipt,request,slot,provider,deadline,version,issued,evidence)
           VALUES(?,?,?,?,?,?,?,?)""",
            (receipt, case, slot, provider, s["deadline"], version, now, pack(proof)),
        )
        s.update(
            receipt=receipt,
            protected=True,
            slot=slot,
            provider=provider,
            ready=ready,
            through=through,
            reason="",
            state={"no": "declined", "withdraw": "withdrawn", "defer": "deferred"}.get(
                s["answer"], "covered"
            ),
        )
        return self._save(db, s, now, "reserve")

    def revoke(self, case, *, epoch=None):
        """Report the loss of the current reserve. The institution owns the gap."""
        with self._case(case) as (db, s, now):
            rejection = self._reject(s, epoch)
            # A reply may race with the provider's withdrawal. Honor a stale
            # loss report only if it refers to this very same live assignment.
            if (
                rejection == "stale"
                and s["protected"]
                and db.execute(
                    "SELECT 1 FROM relief_events WHERE request=? AND epoch=? AND receipt=?",
                    (case, epoch, s["receipt"]),
                ).fetchone()
            ):
                rejection = None
            if rejection or not s["protected"]:
                return dict(s, rejected=rejection or "no_cover")
            db.execute(
                """UPDATE relief_assignments SET revoked=?
                       WHERE request=? AND receipt=?""",
                (now, case, s["receipt"]),
            )
            self._clear(s, "cover_revoked")
            return self._save(db, s, now, "revoke")

    def invite(self, case, *, epoch=None):
        """Make the voluntary decision available locally. No message is sent."""
        with self._case(case) as (db, s, now):
            rejection = self._reject(s, epoch)
            if rejection:
                return dict(s, rejected=rejection)
            if not s["protected"]:
                return dict(s, rejected="no_cover")
            if s["state"] != "covered":
                return dict(
                    s, rejected="already_invited" if s["state"] == "invited" else "already_answered"
                )
            s["state"] = "invited"
            return self._save(db, s, now, "invite")

    def reply(self, case, actor, message):
        """Only a fresh affirmative response can record willingness.

        A negative response to this same immutable case survives a version race.
        No reply ever consumes standby or authorizes a separate dispatch.
        """
        require(
            exact(message, "op", "epoch")
            and integer(message["epoch"])
            and message["op"] in ("yes", "no", "defer", "withdraw")
        )
        with self._case(case) as (db, s, now):
            if not token(actor) or actor != s["volunteer"]:
                raise PermissionError("wrong_volunteer")
            op = message["op"]
            epoch = message["epoch"]
            negative = op in ("no", "withdraw")
            if s["state"] == "closed":
                return dict(s, rejected="closed")
            if epoch < 1 or epoch > s["epoch"] or (epoch != s["epoch"] and not negative):
                return dict(s, rejected="stale")
            if s["answer"] in ("no", "withdraw"):
                return dict(s, rejected="already_answered")
            if not negative:
                if not s["protected"]:
                    return dict(s, rejected="no_cover")
                if s["state"] != "invited" and not (op == "yes" and s["state"] == "deferred"):
                    return dict(s, rejected="not_invited")
            s["answer"] = op
            s["state"] = {
                "no": "declined",
                "withdraw": "withdrawn",
                "yes": "accepted",
                "defer": "deferred",
            }[op]
            return self._save(db, s, now, "reply")

    def history(self, case):
        """Minimal operator history. No requested explanation, relationship or model text."""
        with self._case(case) as (db, _s, _now):
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM relief_events WHERE request=? ORDER BY seq", (case,)
                )
            ]

    def assignment(self, case):
        """Inspect the latest committed local reserve even after revocation or closure."""
        with self._case(case) as (db, _s, _now):
            row = db.execute(
                "SELECT * FROM relief_assignments WHERE request=? ORDER BY version DESC LIMIT 1",
                (case,),
            ).fetchone()
            return dict(dict(row), evidence=json.loads(row["evidence"])) if row else None
