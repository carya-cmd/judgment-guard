"""A local, helper-initiated channel for discovering work and offering interest.

A host authenticates the roles and maintains a fixed catalogue and independent
permission sources. The only effect is a revocable expression of interest in
a steward's local inbox. There is no invitation, reservation or contact route.
"""

import hmac
import json
import math
import secrets
import sqlite3
import time
from contextlib import contextmanager

from .guard import integer, pack, require, token

__all__ = ["Offers"]


def _answer(status="held", receipt=None):
    return {"status": status, "receipt": receipt}


def _version(n):
    require(integer(n) and n > 0, "invalid_version")


def _flags(*values):
    require(all(v is None or type(v) is bool for v in values), "invalid_evidence")


class Offers:
    """Only the host may use the entire interface. See docs/offers.md for role boundaries."""

    def __init__(self, path, *, clock=time.time, ttl=300):
        require(str(path) and str(path) != ":memory:" and callable(clock))
        require(integer(ttl) and 1 <= ttl <= 3600)
        self.path, self.clock, self.ttl = str(path), clock, ttl
        with self._tx(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS offer_catalog (
                task TEXT PRIMARY KEY, work TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS offer_need (
                task TEXT PRIMARY KEY REFERENCES offer_catalog(task),
                beneficiary TEXT NOT NULL, steward TEXT NOT NULL, data TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS offer_access (
                task TEXT NOT NULL REFERENCES offer_catalog(task), actor TEXT NOT NULL,
                denied INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(task, actor))""")
            db.execute("""CREATE TABLE IF NOT EXISTS offer_release (
                receipt TEXT PRIMARY KEY, task TEXT NOT NULL REFERENCES offer_catalog(task),
                actor TEXT NOT NULL, need_version INTEGER NOT NULL, access_version INTEGER NOT NULL,
                at INTEGER NOT NULL, withdrawn INTEGER, UNIQUE(task, actor, need_version, access_version))""")
            db.execute("""CREATE TABLE IF NOT EXISTS offer_secret (
                id INTEGER PRIMARY KEY CHECK(id=1), key BLOB NOT NULL)""")
            if not db.execute("SELECT 1 FROM offer_secret").fetchone():
                db.execute("INSERT INTO offer_secret VALUES(1,?)", (secrets.token_bytes(32),))

    @contextmanager
    def _tx(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
            else:
                # A catalogue read, check or private inspection cannot save a trace.
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _now(self):
        raw = self.clock()
        require(
            type(raw) in (int, float) and 0 <= raw <= 2**53 - 1 and math.isfinite(raw), "bad_clock"
        )
        return int(raw)

    def declare(self, task, work):
        """Administrative setup. Declare all neutral templates before receiving needs."""
        require(token(task) and token(work))
        with self._tx(write=True) as db:
            prev = db.execute("SELECT work FROM offer_catalog WHERE task=?", (task,)).fetchone()
            if prev:
                require(prev["work"] == work, "immutable_task")
                return
            require(not db.execute("SELECT 1 FROM offer_need LIMIT 1").fetchone(), "catalog_closed")
            db.execute("INSERT INTO offer_catalog VALUES(?,?)", (task, work))

    def catalog(self):
        """Return the fixed public list, including tasks for which no need exists."""
        with self._tx() as db:
            return [
                dict(r) for r in db.execute("SELECT task,work FROM offer_catalog ORDER BY task")
            ]

    @staticmethod
    def _current(db, task):
        row = db.execute("SELECT data FROM offer_need WHERE task=?", (task,)).fetchone()
        return json.loads(row["data"]) if row else None

    def current(self, task):
        """Trusted administrative record. Never show this to a helper."""
        require(token(task))
        with self._tx() as db:
            return self._current(db, task)

    def publish(
        self,
        task,
        *,
        version,
        beneficiary,
        steward,
        audience,
        deadline,
        active,
        disclose,
        receive,
        safe,
    ):
        """Set current beneficiary and institution evidence. Only fresh versions take effect."""
        require(all(token(k) for k in (task, beneficiary, steward, audience)))
        _version(version)
        require(integer(deadline), "invalid_deadline")
        _flags(active, disclose, receive, safe)
        record = {
            "task": task,
            "version": version,
            "beneficiary": beneficiary,
            "steward": steward,
            "audience": audience,
            "deadline": deadline,
            "active": active,
            "disclose": disclose,
            "receive": receive,
            "safe": safe,
        }
        with self._tx(write=True) as db:
            require(
                db.execute("SELECT 1 FROM offer_catalog WHERE task=?", (task,)).fetchone(),
                "unknown_task",
            )
            previous = self._current(db, task)
            if previous:
                if version <= previous["version"]:
                    return False
                require(
                    all(
                        record[k] == previous[k]
                        for k in ("beneficiary", "steward", "audience", "deadline")
                    ),
                    "immutable_scope",
                )
                db.execute("UPDATE offer_need SET data=? WHERE task=?", (pack(record), task))
            else:
                db.execute(
                    "INSERT INTO offer_need VALUES(?,?,?,?)",
                    (task, beneficiary, steward, pack(record)),
                )
            return True

    def access(self, task, actor, *, version, audience, authorized, refused):
        """Supply independent eligibility before a search. A prior refusal is terminal."""
        require(all(token(k) for k in (task, actor, audience)))
        _version(version)
        _flags(authorized, refused)
        with self._tx(write=True) as db:
            require(
                db.execute("SELECT 1 FROM offer_catalog WHERE task=?", (task,)).fetchone(),
                "unknown_task",
            )
            row = db.execute(
                "SELECT * FROM offer_access WHERE task=? AND actor=?", (task, actor)
            ).fetchone()
            denied = refused is True or (row is not None and bool(row["denied"]))
            if row and version <= json.loads(row["data"])["version"]:
                # A delayed report of a prior refusal can close a route, never open it.
                if denied and not row["denied"]:
                    db.execute(
                        "UPDATE offer_access SET denied=1 WHERE task=? AND actor=?", (task, actor)
                    )
                return False
            data = pack(
                {
                    "version": version,
                    "audience": audience,
                    "authorized": authorized,
                    "refused": refused,
                }
            )
            db.execute(
                """INSERT INTO offer_access VALUES(?,?,?,?)
                ON CONFLICT(task,actor) DO UPDATE SET denied=excluded.denied,data=excluded.data""",
                (task, actor, int(denied), data),
            )
            return True

    @staticmethod
    def _excluded(db, task, actor, beneficiary, work):
        # Do not route around a refusal by using an alias for the same beneficiary and work.
        row = db.execute(
            """SELECT 1 FROM offer_catalog c JOIN offer_need n ON c.task=n.task
            WHERE n.beneficiary=? AND c.work=? AND
            (EXISTS (SELECT 1 FROM offer_access a WHERE a.task=c.task AND a.actor=? AND a.denied=1)
             OR EXISTS (SELECT 1 FROM offer_release r WHERE r.task=c.task AND r.actor=? AND r.withdrawn IS NOT NULL))
            LIMIT 1""",
            (beneficiary, work, actor, actor),
        ).fetchone()
        if row:
            return True
        # If installed on the refusal register, read the same snapshot inside this transaction.
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='relief_cases'"
        ).fetchone():
            for prior in db.execute("SELECT data FROM relief_cases"):
                s = json.loads(prior["data"])
                if (
                    s["volunteer"] == actor
                    and s["answer"] in ("no", "withdraw")
                    and (
                        s["case"] == task or (s["beneficiary"] == beneficiary and s["work"] == work)
                    )
                ):
                    return True
        return False

    @staticmethod
    def _latest(db, task, actor):
        return db.execute(
            """SELECT * FROM offer_release WHERE task=? AND actor=?
            ORDER BY need_version DESC,access_version DESC LIMIT 1""",
            (task, actor),
        ).fetchone()

    def _eligible(self, db, task, actor, now):
        """The joint view at a single instant. Use only within a transaction."""
        n = self._current(db, task)
        if (
            not n
            or actor in (n["beneficiary"], n["steward"])
            or now >= n["deadline"]
            or any(n[k] is not True for k in ("active", "disclose", "safe"))
        ):
            return None
        row = db.execute(
            "SELECT * FROM offer_access WHERE task=? AND actor=?", (task, actor)
        ).fetchone()
        if not row or row["denied"]:
            return None
        a = json.loads(row["data"])
        if (
            a["authorized"] is not True
            or a["refused"] is not False
            or a["audience"] != n["audience"]
        ):
            return None
        work = db.execute("SELECT work FROM offer_catalog WHERE task=?", (task,)).fetchone()["work"]
        if self._excluded(db, task, actor, n["beneficiary"], work):
            return None
        return n, a, work

    @staticmethod
    def _live(row, basis):
        if not row or not basis or row["withdrawn"] is not None:
            return False
        n, a, _ = basis
        return (
            n["receive"] is True
            and n["version"] == row["need_version"]
            and a["version"] == row["access_version"]
        )

    def _ticket(self, db, actor, basis, at, salt):
        key = db.execute("SELECT key FROM offer_secret WHERE id=1").fetchone()["key"]
        terms = pack(["offer-v1", actor, basis, at, self.ttl, salt]).encode()
        return f"{at:016x}{salt}" + hmac.digest(key, terms, "sha256").hex()

    def check(self, task, actor):
        """Helper-only affirmative inquiry. A read never signals interest to the steward."""
        require(token(task) and token(actor))
        with self._tx() as db:
            now = self._now()
            basis = self._eligible(db, task, actor, now)
            ticket = None
            if (
                basis
                and basis[0]["receive"] is True
                and not self._live(self._latest(db, task, actor), basis)
            ):
                ticket = self._ticket(db, actor, basis, now, secrets.token_hex(8))
            return {"available": bool(basis), "ticket": ticket}

    def _permitted(self, db, task, actor, ticket, now):
        if (
            type(ticket) is not str
            or len(ticket) != 96
            or any(c not in "0123456789abcdef" for c in ticket)
        ):
            return None
        at = int(ticket[:16], 16)
        basis = self._eligible(db, task, actor, now)
        if (
            not basis
            or basis[0]["receive"] is not True
            or not at <= now < at + self.ttl
            or not hmac.compare_digest(ticket, self._ticket(db, actor, basis, at, ticket[16:32]))
            or self._live(self._latest(db, task, actor), basis)
        ):
            return None
        return basis, at

    def destination(self, task, actor, ticket):
        """Show the exact receiving steward before the helper chooses to release."""
        require(token(task) and token(actor))
        with self._tx() as db:
            allowed = self._permitted(db, task, actor, ticket, self._now())
            if allowed:
                basis, _ = allowed
                return basis[0]["steward"]
            return None

    def offer(self, task, actor, ticket):
        """Authenticated helper action. Release only the actor handle and exact task to this steward."""
        require(token(task) and token(actor))
        with self._tx(write=True) as db:
            now = self._now()
            allowed = self._permitted(db, task, actor, ticket, now)
            if not allowed:
                return _answer()
            basis, at = allowed
            n, a, _ = basis
            receipt = secrets.token_hex(16)
            end = self._now()
            if not now <= end < min(n["deadline"], at + self.ttl):
                return _answer()
            db.execute(
                "INSERT INTO offer_release VALUES(?,?,?,?,?,?,NULL)",
                (receipt, task, actor, n["version"], a["version"], end),
            )
            return _answer("offered", receipt)

    def mine(self, task, actor):
        """Private current status. Loss of a basis does not erase the right to withdraw."""
        require(token(task) and token(actor))
        with self._tx() as db:
            row = self._latest(db, task, actor)
            if not row:
                return _answer()
            if row["withdrawn"] is not None:
                return _answer("withdrawn", row["receipt"])
            live = self._live(row, self._eligible(db, task, actor, self._now()))
            return _answer("offered" if live else "inactive", row["receipt"])

    def withdraw(self, task, actor, receipt):
        """Retire the exact latest release. Do not turn withdrawal into a new eligibility signal."""
        require(token(task) and token(actor))
        with self._tx(write=True) as db:
            row = self._latest(db, task, actor)
            if not row or type(receipt) is not str or row["receipt"] != receipt:
                return _answer()
            if row["withdrawn"] is None:
                db.execute(
                    "UPDATE offer_release SET withdrawn=? WHERE receipt=?", (self._now(), receipt)
                )
            return _answer("withdrawn", receipt)

    def inbox(self, steward):
        """Return only current offers to their designated recipient. No list of viewers."""
        require(token(steward))
        with self._tx() as db:
            now = self._now()
            result = []
            for r in db.execute(
                """SELECT r.* FROM offer_release r JOIN offer_need n USING(task)
               WHERE n.steward=? AND r.withdrawn IS NULL ORDER BY r.task,r.actor""",
                (steward,),
            ):
                task, actor = r["task"], r["actor"]
                basis = self._eligible(db, task, actor, now)
                if self._live(r, basis):
                    result.append(
                        {"actor": actor, "task": task, "work": basis[2], "receipt": r["receipt"]}
                    )
            return result
