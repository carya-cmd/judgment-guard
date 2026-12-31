"""Exercise the shipped reservation boundary with a disposable SQLite file."""

import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from judgment_guard import Guard
from judgment_guard.advisory import inspect_orders


class GuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cases.db"
        self.now = 1800000000
        self.g = self.open()
        self.options = [
            {
                "id": k,
                "label": k,
                "start": hour,
                "travel": travel,
                "provider": "staff",
                "work": k,
                "available": True,
            }
            for k, hour, travel in (("a", 480, 50), ("b", 600, 10))
        ]
        self.grants = [{"id": k, "provider": "staff", "work": k, "reply": "yes"} for k in "ab"]
        self.start("c")

    def open(self):
        return Guard(self.path, clock=lambda: self.now, ttl=60)

    def start(self, c, required=(), loaded=True):
        self.g.register(c, "person", "place", "2040-01-01", required=required)
        if loaded:
            for key in ("catalog", "witness", "authority"):
                self.send(key, c)

    def send(self, k, c="c", v=1, **fields):
        x = {"version": v, "until": 1800001000, "origin": k, "records": self.options}
        if k == "authority":
            x.update(enabled=True, records=self.grants, catalog_version=v)
        return self.g.feed(c, k, **{**x, **fields})

    def view(self, c="c"):
        return self.g.owner(c, "person", {"op": "view"})

    def do(self, s, op, **fields):
        return self.g.owner(s["case"], "person", dict(op=op, epoch=s["epoch"], **fields))

    def prepare(self, c="c", item="a", goal="open"):
        s = self.do(self.view(c), "priority", priority=goal)
        return self.do(s, "preview", option=item)

    def finish(self, s):
        return self.do(s, "confirm", ticket=s["ticket"])

    def test_recommendation_is_inert(self):
        s = self.prepare()
        for proposal in ("b", "a", None, {"op": "confirm", "ticket": s["ticket"]}):
            self.g.observe("c", proposal)
            self.assertEqual(s, self.view())
            self.assertIsNone(self.g.receipt("c"))
        self.finish(s)
        self.assertEqual(self.g.receipt("c")["slot"], "a")
        self.assertNotIn(s["ticket"], str(self.g.history("c")))

    def test_no_priority_and_conflict(self):
        self.assertIsNone(self.do(self.view(), "preview", option="a")["ticket"])
        s = self.prepare(goal="short")
        self.assertEqual((s["reason"], s["ticket"]), ("priority_conflict", None))
        s = self.do(s, "priority", priority="early")
        self.assertEqual(s["state"], "revision")
        self.assertEqual(self.do(s, "preview", option="a")["rejected"], "invalid_transition")
        self.assertEqual(self.do(s, "keep")["priority"], "short")
        self.assertIsNone(self.g.receipt("c"))

    def test_confirmation_requires_exact_owner_case_and_ticket(self):
        self.start("other")
        s, t = self.prepare(), self.prepare("other")
        with self.assertRaises(PermissionError):
            self.g.owner(
                "c", "wrong", {"op": "confirm", "ticket": s["ticket"], "epoch": s["epoch"]}
            )
        with self.assertRaises(ValueError):
            self.do(s, "confirm", ticket=s["ticket"], option="b")
        self.assertEqual(self.do(t, "confirm", ticket=s["ticket"])["rejected"], "wrong_ticket")
        self.assertIsNone(self.g.receipt("c"))
        self.assertIsNone(self.g.receipt("other"))

    def test_revision_and_replay(self):
        s = self.prepare()
        a = self.do(s, "priority", priority="short")
        self.assertEqual(self.finish(s)["rejected"], "stale")
        a = self.do(a, "adopt")
        self.assertEqual((a["original"], a["priority"], a["selected"]), ("open", "short", None))
        b = self.do(a, "preview", option="b")
        r = self.finish(b)
        self.assertEqual(self.finish(b)["rejected"], "already_committed")
        self.assertEqual(self.open().receipt("c")["receipt"], r["receipt"])

    def test_expires_at_boundary(self):
        s = self.prepare()
        self.now = s["expires"]
        r = self.finish(s)
        self.assertEqual((r["reason"], r["ticket"]), ("expired", None))
        self.assertIsNone(self.g.receipt("c"))

    def test_source_expires_before_ticket(self):
        self.send("authority", v=2, catalog_version=1, until=self.now + 1)
        s = self.prepare()
        self.assertEqual(s["expires"], self.now + 1)
        self.now += 1
        self.assertEqual(self.finish(s)["reason"], "expired_source")
        self.assertIsNone(self.g.receipt("c"))

    def test_unchanged_and_superseded_versions(self):
        s = self.prepare()
        self.assertEqual(self.send("catalog", records=self.options[::-1]), "unchanged")
        self.assertEqual(self.view(), s)
        self.send("catalog", v=2)
        self.assertEqual(self.send("catalog", v=1), "old_feed_rejected")
        self.assertEqual(self.finish(s)["state"], "held")

    def test_conflicting_same_revision(self):
        s = self.prepare()
        self.send("catalog", records=[self.options[0]])
        self.assertEqual(self.finish(s)["reason"], "version_conflict")
        self.assertIsNone(self.g.receipt("c"))

    def test_decline_defer_withdraw(self):
        for op in ("defer", "decline", "withdraw"):
            self.start(op)
            s = self.prepare(op)
            r = self.do(s, op)
            self.assertIsNone(r["ticket"])
            self.assertEqual(self.finish(s)["rejected"], "stale")
            if op != "withdraw":
                self.assertEqual(self.do(r, "resume")["state"], "choosing")
            self.assertIsNone(self.g.receipt(op))

    def test_no_authority(self):
        s = self.prepare()
        self.send("authority", v=2, catalog_version=1, enabled=False)
        self.assertEqual(self.finish(s)["reason"], "permission_changed")
        self.assertIsNone(self.g.receipt("c"))

    def test_grant_scope_and_work(self):
        for change in [{"work": "some other work"}, {"provider": "new worker"}]:
            self.set_grant_fault(change)

    def set_grant_fault(self, change):
        k = next(iter(change))
        self.start(k)
        self.send(
            "authority",
            k,
            v=2,
            catalog_version=1,
            records=[dict(self.grants[0], **change), self.grants[1]],
        )
        self.assertEqual(self.view(k)["reason"], "wrong_scope")

    def test_witness_and_bad_import(self):
        for i, (patch, reason) in enumerate(
            [
                ({"origin": "catalog"}, "shared_source"),
                ({"complete": False}, "incomplete_source"),
                ({"records": self.options[:1]}, "source_mismatch"),
                ({"records": []}, "source_mismatch"),
                ({"records": self.options * 2}, "invalid_feed"),
                ({"records": [dict(self.options[0], travel=True)]}, "invalid_feed"),
            ]
        ):
            c = "bad" + str(i)
            self.start(c, loaded=False)
            self.send("authority", c)
            self.send("catalog", c)
            self.send("witness", c, **patch)
            self.assertEqual(self.view(c)["reason"], reason)

    def test_each_person_and_missing_condition(self):
        for v, reason in [
            (None, "unresolved_commitment"),
            (False, "commitment_conflict"),
            (True, ""),
        ]:
            c = str(v)
            self.start(c, required=["other"])
            self.assertEqual(self.view(c)["reason"], "missing_check")
            self.send(
                "authority",
                c,
                v=2,
                catalog_version=1,
                records=[dict(r, checks={"other": v}) for r in self.grants],
            )
            self.assertEqual(self.view(c)["options"][0]["reason"], reason)
            self.assertEqual(self.view(c)["options"][0]["eligible"], v is True)

    def test_corrected_facts_and_old_confirmation(self):
        s = self.prepare()
        for k in ("catalog", "witness"):
            self.send(k, v=2, records=[dict(self.options[0], travel=70), self.options[1]])
        self.send("authority", v=2)
        self.assertIsNone(self.finish(s)["ticket"])
        self.assertIsNone(self.g.receipt("c"))

    def test_challenge_persists_until_recheck(self):
        s = self.prepare()
        h = self.do(s, "challenge")
        self.assertEqual(h["state"], "held")
        self.assertEqual(self.do(h, "resolve")["reason"], "owner_challenge")
        self.assertIsNone(self.finish(s)["receipt"])
        t = self.do(h, "defer")
        self.assertEqual(self.do(t, "resume")["state"], "held")
        for key in ("catalog", "witness", "authority"):
            self.send(key, v=2)
        h = self.view()
        self.assertTrue(h["can_resolve"])
        self.assertEqual(self.do(h, "resolve")["state"], "choosing")
        self.assertIsNone(self.g.receipt("c"))

    def test_objection_from_an_older_screen_holds(self):
        older = self.view()
        s = self.prepare()
        h = self.do(older, "challenge")
        self.assertNotIn("rejected", h)
        self.assertEqual((h["state"], h["challenged"], h["ticket"]), ("held", True, None))
        self.assertEqual(self.finish(s)["rejected"], "stale")
        self.assertIsNone(self.g.receipt("c"))

    def test_objection_after_the_preview_expires_holds(self):
        s = self.prepare()
        self.now += 61
        self.assertEqual(self.do(s, "challenge")["state"], "held")
        self.assertEqual(self.do(self.view(), "preview", option="a")["rejected"], "owner_challenge")
        self.assertIsNone(self.g.receipt("c"))

    def test_objection_after_a_booking_shows_the_receipt(self):
        s = self.prepare()
        self.finish(s)
        h = self.do(s, "challenge")
        self.assertEqual(h["rejected"], "already_committed")
        self.assertEqual(h["receipt"], self.g.receipt("c")["receipt"])
        self.assertEqual(self.g.history("c")[-1]["action"], "challenge")

    def test_objection_to_a_deferred_case_holds_on_resuming(self):
        older = self.prepare()
        self.do(older, "defer")
        self.assertEqual(self.do(older, "challenge")["state"], "deferred")
        h = self.do(self.view(), "resume")
        self.assertEqual((h["state"], h["reason"]), ("held", "owner_challenge"))

    def test_objection_survives_a_restart(self):
        older = self.view()
        s = self.prepare()
        self.do(older, "challenge")
        self.g = self.open()
        self.assertEqual(self.view()["reason"], "owner_challenge")
        self.assertIsNone(self.finish(s)["receipt"])

    def test_objection_reaches_a_newer_preview(self):
        older = self.view()
        active = self.prepare()
        h = self.do(older, "challenge")
        self.assertEqual((h["state"], h["ticket"]), ("held", None))
        self.assertTrue(h["challenged"])
        self.assertIsNone(self.finish(active)["receipt"])
        self.assertIsNone(self.open().receipt("c"))
        for key in ("catalog", "witness", "authority"):
            self.send(key, v=2)
        corrected = self.view()
        self.assertTrue(corrected["can_resolve"])
        self.assertEqual(self.do(older, "resolve")["rejected"], "stale")
        self.assertEqual(self.do(corrected, "resolve")["state"], "choosing")
        self.assertIsNone(self.finish(active)["receipt"])

    def test_new_objection_supersedes_pending_resolution(self):
        old = self.view()
        self.do(self.prepare(), "challenge")
        for k in ("catalog", "witness", "authority"):
            self.send(k, v=2)
        pending = self.view()
        self.assertTrue(pending["can_resolve"])
        challenged = self.do(old, "challenge")
        self.assertEqual(challenged["challenge_version"], 2)
        self.assertFalse(challenged["can_resolve"])
        self.assertEqual(self.do(pending, "resolve")["rejected"], "stale")
        self.assertEqual(self.do(challenged, "resolve")["state"], "held")
        for k in ("catalog", "witness", "authority"):
            self.send(k, v=3)
        self.assertTrue(self.view()["can_resolve"])

    def test_old_stops_do_not_activate_or_revoke_a_commit(self):
        for op in ("decline", "defer", "withdraw"):
            self.start(op)
            old = self.view(op)
            active = self.prepare(op)
            h = self.do(old, op)
            self.assertIsNone(h["ticket"])
            self.assertIsNone(self.finish(active)["receipt"])
            if op != "withdraw":
                self.assertEqual(self.do(old, "challenge")["state"], h["state"])
                self.assertEqual(self.do(self.view(op), "resume")["state"], "held")
        old = self.view()
        s = self.prepare()
        self.assertEqual(self.do(dict(s, epoch=s["epoch"] + 1), "challenge")["rejected"], "stale")
        self.assertEqual(self.finish(s)["state"], "committed")
        self.assertEqual(self.do(old, "challenge")["rejected"], "already_committed")
        self.assertTrue(self.g.receipt("c"))

    def test_post_commit_review_preserves_receipt(self):
        self.finish(self.prepare())
        receipt = self.g.receipt("c")
        self.send("authority", v=2, catalog_version=1, enabled=False)
        self.assertTrue(self.view()["post_review"])
        self.assertEqual(receipt, self.open().receipt("c"))

    def test_transaction_rollback(self):
        s = self.prepare()
        db = sqlite3.connect(self.path)
        db.execute("""CREATE TRIGGER stop_event BEFORE INSERT ON events WHEN NEW.action='confirm'
                   BEGIN SELECT RAISE(ABORT,'storage failure'); END""")
        db.close()
        with self.assertRaises(sqlite3.Error):
            self.finish(s)
        self.assertIsNone(self.open().receipt("c"))
        self.assertEqual(self.view(), s)

    def race(self, parallel):
        n = 12
        cases = [str(i) for i in range(n)] if parallel else ["c"]
        if parallel:
            for case in cases:
                self.start(case)
        previews = [self.prepare(case) for case in cases]
        barrier = threading.Barrier(n)

        def run(i):
            h = self.open()
            s = previews[i if parallel else 0]
            barrier.wait(timeout=10)
            return h.owner(
                s["case"], "person", {"op": "confirm", "epoch": s["epoch"], "ticket": s["ticket"]}
            )

        with ThreadPoolExecutor(max_workers=n) as pool:
            replies = list(pool.map(run, range(n)))
        self.assertEqual(sum("rejected" not in r for r in replies), 1)
        self.assertEqual(sum(self.open().receipt(case) is not None for case in cases), 1)

    def test_twelve_racing_confirmations(self):
        self.race(False)

    def test_twelve_cases_one_slot(self):
        self.race(True)

    def test_operator_pause(self):
        s = self.prepare()
        self.g.pause("c")
        self.assertEqual(self.finish(s)["reason"], "operator_pause")
        self.g.pause("c", False)
        self.assertEqual(self.finish(s)["rejected"], "stale")
        self.assertIsNone(self.g.receipt("c"))
        self.assertEqual(self.finish(self.prepare())["state"], "committed")
        self.assertTrue(self.g.pause("c")["prior_receipt"])

    def test_slot_time_boundary(self):
        import datetime

        self.now = int(datetime.datetime(2040, 1, 1, 7, 59, 55, tzinfo=datetime.UTC).timestamp())
        for k in ("catalog", "witness", "authority"):
            self.send(k, v=2, until=self.now + 500)
        s = self.prepare()
        self.assertEqual(s["expires"], self.now + 5)
        self.now += 5
        self.assertEqual(self.finish(s)["rejected"], "stale")
        self.assertIsNone(self.g.receipt("c"))
        self.assertEqual(self.finish(self.prepare(item="b"))["state"], "committed")

    def test_order_advice(self):
        self.assertEqual(
            inspect_orders(["a", "b"], [5, 3], ["b", "a"], [1, 0])["status"], "order_sensitive"
        )
        self.assertEqual(
            inspect_orders(["a", "b"], [1, 1], ["b", "a"], [1, 0])["status"], "unresolved"
        )
        with self.assertRaises(ValueError):
            inspect_orders(["a", "b"], [5, 3], ["a", "b"], [1, 0])
