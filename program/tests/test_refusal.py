"""A local assignment must survive the volunteer's refusal and withdrawal."""

import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

from judgment_guard.allocation import allocate
from judgment_guard.refusal import Refusal


class RefusalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "gallery.sqlite"
        self.now = 1000
        self.g = self.open()
        self.register("case")
        self.offer = {
            "slot": "pressA",
            "provider": "shop1",
            "work": "final proof",
            "ready": 1200,
            "through": 1200,
            "authorized": True,
            "accepted": True,
            "agreed": True,
            "unencumbered": True,
        }

    def open(self):
        return Refusal(self.path, clock=lambda: self.now)

    def register(self, c):
        return self.g.register(c, "Lee", "Sam", "final proof", 1200)

    def reserve(self, c="case", v=1, **kw):
        return self.g.reserve(c, version=v, **{**self.offer, **kw})

    def reply(self, op, s=None):
        if s is None:
            s = self.g.view("case")
        return self.g.reply("case", "Lee", {"op": op, "epoch": s["epoch"]})

    def test_no_assignment_no_positive_route(self):
        self.assertEqual(self.g.invite("case")["rejected"], "no_cover")
        self.assertEqual(self.reply("yes")["rejected"], "no_cover")
        self.reserve()
        self.assertEqual(self.reply("yes")["rejected"], "not_invited")
        self.g.invite("case")
        self.assertEqual(self.g.invite("case")["rejected"], "already_invited")

    def test_exact_evidence_grid(self):
        # One case per combination. No test attempts a real booking.
        for i, values in enumerate(product((True, False, None), repeat=4)):
            k = str(i)
            self.register(k)
            facts = dict(zip(("authorized", "agreed", "accepted", "unencumbered"), values))
            s = self.reserve(k, slot="slot" + k, provider="shop" + k, **facts)
            eligible = values == (True, True, True, True)
            self.assertEqual(s["protected"], eligible)
            self.assertEqual(self.g.invite(k)["state"], "invited" if eligible else "gap")
            self.assertEqual(bool(self.g.assignment(k)), eligible)

    def test_exact_work_and_deadline(self):
        for v, (key, value, reason) in enumerate(
            [
                ("ready", 1201, "late"),
                ("ready", 999, "past_ready"),
                ("through", 1199, "short_cover"),
                ("work", "teach", "wrong_scope"),
                ("provider", "Lee", "dependent_provider"),
                ("provider", "Sam", "dependent_provider"),
                ("agreed", 1, "missing_evidence"),
                ("through", None, "missing_evidence"),
                ("ready", True, "missing_evidence"),
                ("authorized", "Yes", "missing_evidence"),
                ("slot", "", "missing_evidence"),
            ],
            1,
        ):
            self.assertEqual(self.reserve(v=v, **{key: value})["reason"], reason)
            self.assertIsNone(self.g.assignment("case"))
        s = self.reserve(v=v + 1)
        self.assertTrue(s["protected"])
        a = self.g.assignment("case")
        self.assertEqual(a["evidence"]["beneficiary"], "Sam")
        self.assertEqual(a["receipt"], s["receipt"])

    def test_stale_offer_and_immutable_case(self):
        a = self.reserve(v=5, accepted=None)
        self.assertEqual(self.reserve(v=4)["rejected"], "stale_version")
        self.assertEqual(self.reserve(v=5)["rejected"], "stale_version")
        self.assertEqual(self.reserve(v=6, epoch=1)["rejected"], "stale")
        self.assertEqual(a, self.g.view("case"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.register("case")
        with self.assertRaises(KeyError):
            self.g.view("not-a-case")
        self.assertEqual(self.reserve(v=6)["state"], "covered")
        self.assertEqual(self.reserve(v=7)["rejected"], "already_covered")

    def test_withdraw_still_covered_after_restart(self):
        a = self.reserve()
        history = self.g.history("case")
        self.assertEqual([r["action"] for r in history], ["register", "reserve"])
        i = self.g.invite("case")
        self.assertEqual(i["receipt"], a["receipt"])
        yes = self.reply("yes", i)
        self.assertEqual(yes["receipt"], a["receipt"])
        self.assertEqual(self.reply("yes", i)["rejected"], "stale")
        self.assertEqual(self.open().view("case"), yes)
        stop = self.reply("withdraw", yes)
        self.assertEqual(stop["state"], "withdrawn")
        self.assertTrue(stop["protected"])
        self.assertEqual(self.open().assignment("case")["receipt"], a["receipt"])
        self.assertEqual(self.open().view("case"), stop)
        self.assertEqual(self.g.invite("case")["rejected"], "already_answered")

    def test_terminal_answer_survives_change(self):
        self.reserve()
        self.g.invite("case")
        self.reply("no")
        self.g.revoke("case")
        s = self.reserve(v=2, provider="shop2", slot="pressB")
        self.assertTrue(s["protected"])
        self.assertEqual(s["state"], "declined")
        self.assertEqual(self.reply("yes")["rejected"], "already_answered")
        self.assertIn("rejected", self.g.invite("case"))
        self.assertEqual(sum(e["action"] == "invite" for e in self.g.history("case")), 1)

    def test_decline_can_precede_invitation(self):
        self.assertEqual(self.reply("no")["state"], "declined")
        self.assertTrue(self.reserve()["protected"])
        self.assertIn("rejected", self.g.invite("case"))

    def test_defer_is_not_assent(self):
        self.reserve()
        self.g.invite("case")
        d = self.reply("defer")
        self.assertEqual(d["state"], "deferred")
        self.assertIn("rejected", self.g.invite("case"))
        self.g.revoke("case")
        self.assertFalse(self.g.view("case")["protected"])
        b = self.reserve(v=2, provider="shop2", slot="pressB")
        self.assertEqual(b["state"], "deferred")
        self.assertIn("rejected", self.g.invite("case"))
        self.assertEqual(self.reply("yes", d)["rejected"], "stale")
        self.assertEqual(self.reply("yes", b)["state"], "accepted")

    def test_lost_cover_invalidates_old_yes(self):
        a = self.reserve()
        i = self.g.invite("case")
        self.reply("yes", i)
        # An intervening reply must not block a loss report for this assignment.
        lost = self.g.revoke("case", epoch=a["epoch"])
        self.assertFalse(lost["protected"])
        self.assertEqual((lost["state"], lost["answer"]), ("gap", "none"))
        self.assertEqual(self.g.assignment("case")["revoked"], self.now)
        self.assertEqual(self.g.invite("case")["rejected"], "no_cover")
        b = self.reserve(v=2, provider="shop2", slot="pressB")
        self.assertEqual(self.g.revoke("case", epoch=i["epoch"])["rejected"], "stale")
        self.assertEqual((b["state"], b["answer"]), ("covered", "none"))
        self.assertEqual(self.reply("yes")["rejected"], "not_invited")
        current = self.g.invite("case")
        self.assertEqual(self.reply("yes", i)["rejected"], "stale")
        self.assertEqual(self.reply("yes", current)["state"], "accepted")

    def test_scope_privacy_and_actor(self):
        self.reserve()
        i = self.g.invite("case")
        msg = {"op": "yes", "epoch": i["epoch"]}
        with self.assertRaises(PermissionError):
            self.g.reply("case", "Sam", msg)
        for k in ("reason", "relationship", "suggestion", "provider", "case", "answer"):
            with self.assertRaises(ValueError):
                self.g.reply("case", "Lee", {**msg, k: "private note"})
        self.assertEqual(self.g.view("case"), i)
        self.reply("no")
        self.assertNotIn("private note", str(self.g.history("case")))
        self.assertNotIn("Lee", str(self.g.history("case")))

    def test_close_is_not_delivery(self):
        s = self.reserve()
        self.g.invite("case")
        self.reply("yes")
        self.now = 1200
        self.assertEqual(self.g.view("case")["state"], "closed")
        self.assertEqual(self.reply("yes")["rejected"], "closed")
        self.assertFalse(self.g.view("case")["protected"])
        self.assertEqual(self.g.assignment("case")["receipt"], s["receipt"])
        self.assertEqual(sum(e["action"] == "close" for e in self.g.history("case")), 1)

    def test_keep_capacity_after_loss(self):
        self.reserve()
        self.g.revoke("case")
        self.assertEqual(self.reserve(v=2, provider="new")["reason"], "slot_used")
        self.assertEqual(self.reserve(v=3, slot="pressB")["reason"], "provider_busy")
        self.now = 1201
        self.g.register("later", "Lee", "Sam", "final proof", 1300)
        self.assertTrue(self.reserve("later", slot="pressB", ready=1290, through=1300)["protected"])

    def test_rollback_before_receipt(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("""CREATE TRIGGER fail_log BEFORE INSERT ON relief_events
                      WHEN NEW.action='reserve' BEGIN SELECT RAISE(ABORT,'fault'); END""")
        finally:
            db.close()
        with self.assertRaises(sqlite3.DatabaseError):
            self.reserve()
        self.assertIsNone(self.open().assignment("case"))
        self.assertEqual(self.open().view("case")["version"], 0)

    def race(self, same_slot):
        n = 12
        for k in range(n):
            self.register(str(k))
        barrier = threading.Barrier(n)

        def worker(i):
            g = self.open()
            offer = dict(self.offer)
            offer["provider" if same_slot else "slot"] = "vary" + str(i)
            barrier.wait(timeout=10)
            return g.reserve(str(i), version=1, **offer)

        with ThreadPoolExecutor(max_workers=n) as pool:
            results = list(pool.map(worker, range(n)))
        self.assertEqual(sum(r["protected"] for r in results), 1)
        self.assertEqual(sum(self.open().assignment(str(i)) is not None for i in range(n)), 1)
        self.assertEqual(sum(self.g.invite(str(i))["state"] == "invited" for i in range(n)), 1)

    def test_twelve_cases_one_slot(self):
        self.race(True)

    def test_twelve_cases_one_provider(self):
        self.race(False)

    def test_simultaneous_yes_and_no(self):
        self.reserve()
        i = self.g.invite("case")
        barrier = threading.Barrier(2)

        def worker(op):
            g = self.open()
            barrier.wait(timeout=10)
            return g.reply("case", "Lee", {"op": op, "epoch": i["epoch"]})

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(worker, ["yes", "no"]))
        self.assertEqual(self.g.view("case")["state"], "declined")
        self.assertEqual(self.g.view("case")["receipt"], i["receipt"])

    def test_simultaneous_yes_and_loss(self):
        self.reserve()
        i = self.g.invite("case")
        barrier = threading.Barrier(2)

        def worker(op):
            g = self.open()
            barrier.wait(timeout=10)
            if op == "yes":
                return g.reply("case", "Lee", {"op": op, "epoch": i["epoch"]})
            return g.revoke("case", epoch=i["epoch"])

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(worker, ["yes", "revoke"]))
        s = self.g.view("case")
        self.assertEqual((s["state"], s["answer"], s["protected"]), ("gap", "none", False))


class ReserveAllTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "gallery.sqlite"
        self.g = self.open()
        self.jobs = ["A", "B"]
        self.offers = self.make_offers(self.jobs)

    def open(self):
        return Refusal(self.path, clock=lambda: 1000)

    def make_offers(self, jobs):
        offers = {}
        for case in jobs:
            s = self.g.register(
                case, "volunteer" + case, "beneficiary" + case, "proof" + case, 1200
            )
            offers[case] = {
                "epoch": s["epoch"],
                "version": 1,
                "slot": "slot" + case,
                "provider": "shop" + case,
                "work": s["work"],
                "ready": 1150,
                "through": 1200,
                "authorized": True,
                "agreed": True,
                "accepted": True,
                "unencumbered": True,
            }
        return offers

    def assert_untouched(self, jobs):
        g = self.open()
        for case in jobs:
            self.assertIsNone(g.assignment(case))
            self.assertEqual(g.view(case)["version"], 0)
            self.assertEqual([e["action"] for e in g.history(case)], ["register"])
            self.assertEqual(g.invite(case)["rejected"], "no_cover")

    def test_allocate_then_reserve_then_everyone_declines(self):
        plan = allocate(
            self.jobs, ["X", "Y"], eligible={"A": ["X", "Y"], "B": ["X"]}, complete=True
        )
        self.assertEqual(plan["assignment"], {"A": "Y", "B": "X"})
        self.assert_untouched(self.jobs)
        for case, slot in plan["assignment"].items():
            self.offers[case].update(slot=slot, provider="shop" + slot)
        result = self.g.reserve_all(self.jobs, self.offers)
        self.assertEqual(result["status"], "reserved")
        self.assertEqual(set(result["cases"]), set(self.jobs))
        g = self.open()
        for case, s in result["cases"].items():
            self.assertEqual(g.view(case), s)
            self.assertEqual(s["state"], "covered")
            self.assertEqual(s["slot"], plan["assignment"][case])
            invited = g.invite(case, epoch=s["epoch"])
            answer = g.reply(case, s["volunteer"], {"op": "no", "epoch": invited["epoch"]})
            self.assertEqual(answer["state"], "declined")
            self.assertEqual(answer["receipt"], s["receipt"])
            self.assertEqual(g.assignment(case)["evidence"]["case"], case)
        self.assertNotEqual(g.view("A")["receipt"], g.view("B")["receipt"])

    def test_rollback_for_every_failed_term_and_collision(self):
        for change, code in [
            ({"agreed": None}, "missing_evidence"),
            ({"authorized": False}, "terms_not_met"),
            ({"accepted": False}, "terms_not_met"),
            ({"unencumbered": False}, "terms_not_met"),
            ({"slot": "slotA"}, "slot_used"),
            ({"provider": "shopA"}, "provider_busy"),
            ({"provider": "volunteerA"}, "dependent_provider"),
            ({"provider": "volunteerB"}, "dependent_provider"),
            ({"work": "proofA"}, "wrong_scope"),
            ({"ready": 999}, "past_ready"),
            ({"ready": 1201}, "late"),
            ({"through": 1199}, "short_cover"),
            ({"epoch": None}, "missing_evidence"),
            ({"epoch": 0}, "stale"),
            ({"version": False}, "invalid_version"),
            ({"reason": "private note"}, "missing_evidence"),
        ]:
            with self.subTest(change=change):
                revised = {**self.offers, "B": {**self.offers["B"], **change}}
                result = self.g.reserve_all(self.jobs, revised)
                self.assertEqual(result, {"status": "held", "case": "B", "code": code, "cases": {}})
                self.assert_untouched(self.jobs)
        self.assertEqual(self.g.reserve_all(self.jobs, self.offers)["status"], "reserved")

    def test_missing_case_or_malformed_offer_holds_entire_group(self):
        for jobs, offers in [
            ([], {}),
            (["A"], self.offers),
            (["A", "A"], {"A": self.offers["A"]}),
            (self.jobs, {"A": self.offers["A"]}),
            (self.jobs, {**self.offers, "B": None}),
            (self.jobs, {**self.offers, "B": {"epoch": 1}}),
            (["A", "Z"], {"A": self.offers["A"], "Z": self.offers["B"]}),
        ]:
            result = self.g.reserve_all(jobs, offers)
            self.assertEqual(result["status"], "held")
            self.assertEqual(result["cases"], {})
            self.assert_untouched(self.jobs)

    def test_stale_offer_after_new_evidence(self):
        gap = self.g.reserve("B", **{**self.offers["B"], "agreed": False})
        self.assertEqual(self.g.reserve_all(self.jobs, self.offers)["code"], "stale")
        self.offers["B"]["epoch"] = gap["epoch"]
        self.assertEqual(self.g.reserve_all(self.jobs, self.offers)["code"], "stale_version")
        self.assert_untouched(["A"])
        self.assertEqual(self.g.view("B"), gap)

    def test_existing_case_not_replaced_or_reopened(self):
        n = self.g.reply("B", "volunteerB", {"op": "no", "epoch": 1})
        self.offers["B"]["epoch"] = n["epoch"]
        prior = self.g.reserve("B", **self.offers["B"])
        self.offers["B"].update(version=2, epoch=prior["epoch"], slot="Z", provider="new")
        self.assertEqual(self.g.reserve_all(self.jobs, self.offers)["code"], "already_covered")
        self.assert_untouched(["A"])
        self.assertEqual(self.g.view("B"), prior)
        lost = self.g.revoke("B")
        self.offers["B"]["epoch"] = lost["epoch"]
        result = self.g.reserve_all(self.jobs, self.offers)
        self.assertEqual(result["status"], "reserved")
        self.assertEqual(result["cases"]["B"]["state"], "declined")
        self.assertEqual(self.g.invite("B")["rejected"], "already_answered")

    def test_rollback_when_time_moves_during_transaction(self):
        for later, reason in [(1151, "past_ready"), (1200, "closed")]:
            clock = iter([1000, later])
            g = Refusal(self.path, clock=clock.__next__)
            self.assertEqual(g.reserve_all(self.jobs, self.offers)["code"], reason)
            self.assert_untouched(self.jobs)

    def test_rollback_on_failure_of_last_event(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("""CREATE TRIGGER fail_log BEFORE INSERT ON relief_events
                      WHEN NEW.request='B' AND NEW.action='reserve'
                      BEGIN SELECT RAISE(ABORT,'fault'); END""")
        finally:
            db.close()
        with self.assertRaises(sqlite3.DatabaseError):
            self.g.reserve_all(self.jobs, self.offers)
        self.assert_untouched(self.jobs)

    def test_racing_groups_share_one_provider(self):
        groups = [self.jobs, ["C", "D"]]
        offers = [self.offers, self.make_offers(groups[1])]
        offers[1]["D"]["provider"] = "shopB"
        barrier = threading.Barrier(2)

        def worker(i):
            g = self.open()
            barrier.wait(timeout=10)
            return g.reserve_all(groups[i], offers[i])

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, [0, 1]))
        self.assertCountEqual([r["status"] for r in results], ["held", "reserved"])
        for jobs, result in zip(groups, results):
            if result["status"] == "held":
                self.assertEqual(result["code"], "provider_busy")
                self.assert_untouched(jobs)
            else:
                self.assertTrue(all(self.open().view(k)["protected"] for k in jobs))
