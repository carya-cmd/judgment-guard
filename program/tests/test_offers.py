"""Demonstrate private checks, scoped release and effective withdrawal."""

import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

from judgment_guard.offers import Offers
from judgment_guard.refusal import Refusal

BLOCKED = {"available": False, "ticket": None}
HELD = {"status": "held", "receipt": None}


class OfferTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "desk.sqlite"
        self.now = 1_000
        self.g = self.open()
        for task, work in [
            ("proof", "Print one proof"),
            ("edit", "Edit one paragraph"),
            ("other", "Print one proof"),
        ]:
            self.g.declare(task, work)
        self.need = {
            "beneficiary": "Mira",
            "steward": "Desk",
            "audience": "Club",
            "active": True,
            "disclose": True,
            "receive": True,
            "safe": True,
            "deadline": 2_000,
        }
        self.member = {"audience": "Club", "authorized": True, "refused": False}

    def open(self):
        return Offers(self.path, clock=lambda: self.now)

    def publish(self, version=1, task="proof", **kw):
        return self.g.publish(task, version=version, **{**self.need, **kw})

    def access(self, version=1, task="proof", actor="Lee", **kw):
        return self.g.access(task, actor, version=version, **{**self.member, **kw})

    def ticket(self, task="proof", actor="Lee"):
        v = self.g.check(task, actor)
        self.assertTrue(v["available"])
        self.assertIsNotNone(v["ticket"])
        self.assertEqual(self.g.destination(task, actor, v["ticket"]), "Desk")
        return v["ticket"]

    def live(self):
        self.publish()
        self.access()
        return self.ticket()

    def offer(self):
        t = self.live()
        result = self.g.offer("proof", "Lee", t)
        self.assertEqual(result["status"], "offered")
        return result["receipt"]

    def test_general_catalog_is_independent_of_need(self):
        first = self.g.catalog()
        self.assertEqual([c["task"] for c in first], ["edit", "other", "proof"])
        self.assertIsNone(self.g.current("proof"))
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.publish()
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.access()
        self.ticket()
        self.g.declare("proof", "Print one proof")
        with self.assertRaisesRegex(ValueError, "immutable_task"):
            self.g.declare("proof", "Something else")
        with self.assertRaisesRegex(ValueError, "catalog_closed"):
            self.g.declare("new", "Specific appeal")
        self.publish(2, active=False)
        self.assertEqual(self.g.catalog(), first)
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)

    def test_no_durable_read_trace(self):
        self.live()
        before = self.path.read_bytes()
        self.assertNotEqual(self.ticket(), self.ticket())
        for _ in range(5):
            self.g.catalog()
            self.ticket()
            self.assertEqual(self.g.check("other", "Lee"), BLOCKED)
            self.assertEqual(self.g.mine("proof", "Lee"), HELD)
            self.assertEqual(self.g.inbox("Desk"), [])
            self.now += 1
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.open().inbox("Desk"), [])

    def test_insufficient_evidence_indistinguishable(self):
        self.access()
        for i, change in enumerate(
            [
                {"active": False},
                {"safe": False},
                {"disclose": None},
                {"safe": None},
                {"active": None},
                {"disclose": False},
            ],
            1,
        ):
            self.publish(i, **change)
            self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertEqual(self.g.check("unknown", "Lee"), BLOCKED)
        self.assertIsNone(self.g.destination("proof", "Lee", None))
        self.assertEqual(self.g.offer("proof", "Lee", None), HELD)

    def test_distinguish_receiving_from_disclosing(self):
        self.access()
        for version, receive in enumerate((False, None), 1):
            self.publish(version, receive=receive)
            self.assertEqual(self.g.check("proof", "Lee"), {"available": True, "ticket": None})
            self.assertEqual(self.g.offer("proof", "Lee", None), HELD)
        self.publish(3, receive=True, disclose=False)
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.publish(4, receive=True)
        self.ticket()

    def test_full_evidence_grid(self):
        # Every pattern receives a fresh member handle so that a prior refusal
        # in one test case does not impose a permanent exclusion in another.
        totals = [0, 0]
        for i, (active, disclose, receive, safe, authorized, refused) in enumerate(
            product((True, False, None), repeat=6), 1
        ):
            actor = f"H{i}"
            self.publish(i, active=active, disclose=disclose, receive=receive, safe=safe)
            self.access(actor=actor, authorized=authorized, refused=refused)
            expected = (
                all(v is True for v in [active, disclose, safe, authorized]) and refused is False
            )
            view = self.g.check("proof", actor)
            self.assertEqual(view["available"], expected)
            self.assertEqual(view["ticket"] is not None, expected and receive is True)
            totals[0] += view["available"]
            totals[1] += self.g.offer("proof", actor, view["ticket"])["status"] == "offered"
        self.assertEqual(totals, [3, 1])

    def test_inbox_scope_and_restart(self):
        r = self.offer()
        g = self.open()
        self.assertEqual(g.mine("proof", "Lee"), {"status": "offered", "receipt": r})
        self.assertEqual(
            g.inbox("Desk"),
            [{"task": "proof", "actor": "Lee", "work": "Print one proof", "receipt": r}],
        )
        self.assertEqual(g.inbox("wrong"), [])
        self.assertEqual(g.mine("proof", "Kim"), HELD)
        self.assertEqual(g.withdraw("proof", "Kim", r), HELD)
        self.assertEqual(g.withdraw("edit", "Lee", r), HELD)
        self.assertEqual(len(g.inbox("Desk")), 1)
        self.assertEqual(g.check("proof", "Lee"), {"available": True, "ticket": None})

    def test_withdrawal_is_terminal(self):
        r = self.offer()
        for _ in range(2):
            self.assertEqual(
                self.g.withdraw("proof", "Lee", r), {"status": "withdrawn", "receipt": r}
            )
        self.publish(2)
        self.access(2)
        self.assertEqual(self.open().mine("proof", "Lee")["status"], "withdrawn")
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertEqual(self.g.inbox("Desk"), [])
        self.access(actor="Kim")
        self.ticket(actor="Kim")

    def test_inactive_release_remains_withdrawable(self):
        r = self.offer()
        self.publish(2, disclose=False)
        self.assertEqual(self.g.mine("proof", "Lee"), {"status": "inactive", "receipt": r})
        self.assertEqual(self.g.inbox("Desk"), [])
        self.now = 2_001
        self.assertEqual(self.g.withdraw("proof", "Lee", r)["status"], "withdrawn")

    def test_malformed_fields(self):
        for version in [0, True, -9, 1.2]:
            with self.assertRaisesRegex(ValueError, "invalid_version"):
                self.publish(version)
        for invalid in ["True", 1, [], {}]:
            with self.assertRaisesRegex(ValueError, "invalid_evidence"):
                self.publish(disclose=invalid)
            with self.assertRaisesRegex(ValueError, "invalid_evidence"):
                self.access(refused=invalid)
        with self.assertRaises(ValueError):
            self.access(actor=" ")
        with self.assertRaises(ValueError):
            self.publish(task="undeclared")
        with self.assertRaises(ValueError):
            self.access(task="undeclared")
        with self.assertRaises(ValueError):
            Offers(self.path, ttl=True)
        self.now = float("nan")
        with self.assertRaisesRegex(ValueError, "bad_clock"):
            self.g.check("proof", "Lee")

    def test_scope_immutable_stale_cannot_reopen(self):
        self.publish(2, active=False)
        self.assertFalse(self.publish(1))
        self.assertFalse(self.publish(2))
        self.assertEqual(
            self.g.current("proof"), {**self.need, "task": "proof", "version": 2, "active": False}
        )
        for field, value in [
            ("beneficiary", "Other"),
            ("audience", "Other"),
            ("steward", "Other"),
            ("deadline", 2_001),
        ]:
            with self.assertRaisesRegex(ValueError, "immutable_scope"):
                self.publish(3, **{field: value})
        self.publish(4)
        self.access(2, authorized=False)
        self.assertFalse(self.access(1))
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)

    def test_who_can_see(self):
        self.publish()
        for actor in ["Desk", "Mira"]:
            self.access(actor=actor)
            self.assertEqual(self.g.check("proof", actor), BLOCKED)
        self.access(actor="Lee", audience="Wrong")
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.access(2)
        self.ticket()

    def test_no_ticket_transfer_no_replay(self):
        t = self.live()
        self.publish(task="other")
        self.access(task="other")
        self.access(actor="Kim")
        for scope in [("other", "Lee"), ("proof", "Kim")]:
            self.assertEqual(self.g.offer(*scope, t), HELD)
            self.assertIsNone(self.g.destination(*scope, t))
        for malformed in [False, [], None, "", t + "a", t[:-1] + "x", "0" * 96]:
            self.assertEqual(self.g.offer("proof", "Lee", malformed), HELD)
        self.assertEqual(self.g.inbox("Desk"), [])
        self.assertEqual(self.open().offer("proof", "Lee", t)["status"], "offered")
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)
        self.assertIsNone(self.g.destination("proof", "Lee", t))

    def test_loss_recovery_requires_fresh_release(self):
        t = self.live()
        self.access(2, authorized=False)
        self.access(3)
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)
        t = self.ticket()
        self.publish(2, receive=False)
        self.publish(3)
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)
        first = self.g.offer("proof", "Lee", self.ticket())["receipt"]
        self.access(4, authorized=False)
        self.assertEqual(self.g.inbox("Desk"), [])
        self.access(5)
        self.assertEqual(self.g.inbox("Desk"), [])
        self.assertEqual(self.g.mine("proof", "Lee")["status"], "inactive")
        second = self.g.offer("proof", "Lee", self.ticket())["receipt"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.g.withdraw("proof", "Lee", first), HELD)
        self.assertEqual(self.g.inbox("Desk")[0]["receipt"], second)

    def test_expiry_and_cutoff(self):
        t = self.live()
        self.now = 1_299
        self.assertEqual(self.g.destination("proof", "Lee", t), "Desk")
        self.now = 1_300
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)
        self.now = 1_999
        t = self.ticket()
        self.assertEqual(self.g.offer("proof", "Lee", t)["status"], "offered")
        self.now = 2_000
        self.assertEqual(self.g.inbox("Desk"), [])
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertEqual(self.g.mine("proof", "Lee")["status"], "inactive")

    def test_cutoff_during_release(self):
        t = self.live()
        self.g.clock = iter([1_000, 1_300]).__next__
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)
        self.assertEqual(self.open().inbox("Desk"), [])

    def test_late_refusal_and_alias(self):
        self.publish()
        self.publish(task="other")
        self.publish(task="edit")
        self.access(2)
        self.access(task="other")
        self.access(task="edit")
        ticket = self.ticket("other")
        self.assertFalse(self.access(1, refused=True))
        self.access(3, refused=False)
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertEqual(self.g.check("other", "Lee"), BLOCKED)
        self.assertEqual(self.g.offer("other", "Lee", ticket), HELD)
        self.ticket("edit")

    def test_older_same_case_refusal(self):
        t = self.live()
        previous = Refusal(self.path, clock=lambda: self.now)
        initial = previous.register("proof", "Lee", "Mira", "A differently labelled task", 2_000)
        previous.reply("proof", "Lee", {"op": "no", "epoch": initial["epoch"]})
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertEqual(self.g.offer("proof", "Lee", t), HELD)

    def test_older_same_beneficiary_work(self):
        self.offer()
        previous = Refusal(self.path, clock=lambda: self.now)
        previous.register("different-id", "Lee", "Mira", "Print one proof", 2_000)
        previous.reserve(
            "different-id",
            version=1,
            slot="X",
            provider="Alder",
            work="Print one proof",
            ready=1_950,
            through=2_000,
            authorized=True,
            agreed=True,
            accepted=True,
            unencumbered=True,
        )
        opened = previous.invite("different-id")
        yes = previous.reply("different-id", "Lee", {"op": "yes", "epoch": opened["epoch"]})
        self.assertEqual(len(self.g.inbox("Desk")), 1)
        previous.reply("different-id", "Lee", {"op": "withdraw", "epoch": yes["epoch"]})
        self.assertEqual(self.g.inbox("Desk"), [])
        self.assertEqual(self.g.check("proof", "Lee"), BLOCKED)
        self.assertIsNone(previous.assignment("different-id")["revoked"])

    def test_rollback(self):
        t = self.live()
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TRIGGER pause AFTER INSERT ON offer_release
                     BEGIN SELECT RAISE(ABORT,'pause'); END""")
        db.close()
        with self.assertRaises(sqlite3.IntegrityError):
            self.g.offer("proof", "Lee", t)
        self.assertEqual(self.g.inbox("Desk"), [])
        self.assertEqual(self.g.mine("proof", "Lee"), HELD)

    def test_racing_offers(self):
        ticket = self.live()
        b = threading.Barrier(10)

        def release(_):
            b.wait()
            return self.g.offer("proof", "Lee", ticket)["status"]

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(release, range(10)))
        self.assertEqual(results.count("offered"), 1)
        self.assertEqual(results.count("held"), 9)
        self.assertEqual(len(self.g.inbox("Desk")), 1)

    def test_racing_loss(self):
        ticket = self.live()
        b = threading.Barrier(2)

        def act(fn):
            b.wait()
            return fn()

        with ThreadPoolExecutor(max_workers=2) as pool:
            r = pool.submit(act, lambda: self.g.offer("proof", "Lee", ticket))
            v = pool.submit(act, lambda: self.publish(2, active=False))
            self.assertIn(r.result()["status"], ("offered", "held"))
            self.assertTrue(v.result())
        self.assertEqual(self.g.inbox("Desk"), [])
        self.publish(3)
        self.assertEqual(self.g.inbox("Desk"), [])


if __name__ == "__main__":
    unittest.main()
