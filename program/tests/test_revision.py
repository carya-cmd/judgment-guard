"""Independent tests of the one-inquiry revision contract."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from threading import Barrier

from judgment_guard.revision import Revision, gallery

WHY = "Does the original stay with me throughout?"
OWNER = "Lee"
SCOPE = "workshop"
ORIGINAL = "Digital copy"


def make(items=None):
    return Revision(SCOPE, OWNER, gallery() if items is None else items, ORIGINAL)


class RevisionTest(unittest.TestCase):
    def setUp(self):
        self.r = make()
        self.v = self.r.preview()

    def step(self, f, *args):
        old = self.v["version"]
        self.v = f(*args, version=old)
        self.assertNotEqual(old, self.v["version"])
        self.assertEqual(self.v, self.r.preview())
        return self.v

    def reject(self, f, *args, version=None):
        before = self.r.preview()
        with self.assertRaises(ValueError):
            f(*args, version=before["version"] if version is None else version)
        self.assertEqual(self.r.preview(), before)

    def challenge(self, mode="replace"):
        self.step(self.r.challenge, OWNER, WHY, mode)

    def answer(self, item, answer, source="desk"):
        return self.step(self.r.attest, SCOPE, WHY, item, source, answer)

    def complete(self, mode="replace", positive="BC"):
        self.challenge(mode)
        for desk in "ABCD":
            self.answer(desk, desk in positive)

    def test_representation_can_merge_and_split_options(self):
        self.assertEqual(self.v["active"], ["A", "B"])
        self.complete()
        v = self.v
        self.assertEqual(v["before"], ["A", "B"])
        self.assertEqual(v["after"], ["B", "C"])
        self.assertEqual(v["added"], ["C"])
        self.assertEqual(v["removed"], ["A"])
        self.assertFalse(v["held"])
        self.assertTrue(v["can_adopt"])
        self.assertFalse(v["active"])
        self.reject(self.r.at_use, OWNER)
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.r.at_use(OWNER, version=self.v["version"]), ["B", "C"])
        self.assertFalse(self.v["can_adopt"])
        self.reject(self.r.adopt, OWNER)

    def test_explicit_mode_switch_with_identical_facts(self):
        self.complete()
        self.step(self.r.adopt, OWNER)
        old = self.v["version"]
        self.challenge("retain")
        self.assertEqual(self.v["state"], "pending")
        self.assertEqual(self.v["after"], ["B"])
        self.assertFalse(self.v["held"])
        self.assertFalse(self.v["active"])
        self.assertEqual(self.v["rows"][2]["reason"], "proxy")
        self.reject(self.r.adopt, OWNER, version=old)
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.v["active"], ["B"])

    def test_new_question_requires_new_answers(self):
        self.complete()
        old = self.v["version"]
        new = "Is the original always in my hands?"
        self.step(self.r.challenge, OWNER, new, "replace")
        self.assertEqual(self.v["held"], list("ABCD"))
        self.assertTrue(all(r["evidence"] == {} for r in self.v["rows"]))
        self.reject(self.r.attest, SCOPE, WHY, "A", "desk", True)
        self.reject(self.r.attest, SCOPE, new, "A", "desk", True, version=old)
        self.reject(self.r.adopt, OWNER)

    def test_pending_holds_not_losses(self):
        self.challenge()
        self.answer("B", False)
        self.answer("D", True)
        self.assertEqual(self.v["held"], ["A", "C"])
        self.assertEqual(self.v["removed"], ["B"])
        self.assertEqual(self.v["after"], ["D"])
        self.assertFalse(self.v["can_adopt"])
        self.reject(self.r.adopt, OWNER)

    def test_no_unnecessary_evidence_on_excluded_options(self):
        self.challenge("retain")
        self.answer("A", False)
        self.answer("B", True)
        self.assertTrue(self.v["can_adopt"])
        self.assertEqual(self.v["held"], [])
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.v["active"], ["B"])
        self.challenge("replace")
        self.assertEqual(self.v["held"], ["C", "D"])
        self.reject(self.r.adopt, OWNER)

    def test_empty_result_is_distinct_from_an_unresolved_question(self):
        self.complete(positive="")
        self.assertEqual(self.v["after"], [])
        self.assertTrue(self.v["can_adopt"])
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.v["state"], "adopted")
        self.assertEqual(self.r.at_use(OWNER, version=self.v["version"]), [])

    def test_more_reports_cannot_vote_away_a_conflict(self):
        self.complete()
        self.answer("A", True, "witness")
        self.answer("A", False, "manager")
        self.assertEqual(self.v["rows"][0]["fact"], "conflict")
        self.reject(self.r.adopt, OWNER)
        self.answer("A", None, "witness")
        self.assertTrue(self.v["can_adopt"])
        self.assertEqual(self.v["rows"][0]["fact"], "no")
        self.reject(self.r.attest, SCOPE, WHY, "A", "witness", None)

    def test_dispute_does_not_edit_scope_goal_or_source(self):
        self.complete()
        self.step(self.r.adopt, OWNER)
        prior = self.v
        self.step(self.r.dispute, OWNER, "B", "The written terms require drop-off.")
        for key in ("scope", "owner", "proxy", "question", "mode", "before"):
            self.assertEqual(prior[key], self.v[key])
        self.assertEqual(self.v["rows"][1]["evidence"], {"desk": True})
        self.assertEqual(self.v["rows"][1]["fact"], "disputed")
        self.assertEqual(self.v["held"], ["B"])
        self.assertEqual(self.v["active"], [])
        self.answer("B", False)
        self.assertEqual(self.v["held"], ["B"])
        self.reject(self.r.adopt, OWNER)
        self.step(self.r.resolve, SCOPE, WHY, "B", "review", False, "Drop-off confirmed.")
        self.assertEqual(self.v["rows"][1]["evidence"], {"review": False})
        self.assertEqual(self.v["after"], ["C"])
        self.assertEqual(self.v["active"], [])
        self.assertEqual(
            [h["action"] for h in self.v["history"][-3:]], ["dispute", "attest", "resolve"]
        )
        self.assertEqual(self.v["history"][-1]["detail"]["reason"], "Drop-off confirmed.")

    def test_resolution_needs_an_actual_discrepancy_and_reason(self):
        self.complete()
        self.reject(self.r.resolve, SCOPE, WHY, "A", "review", True, "Checked.")
        self.answer("A", True, "other")
        self.reject(self.r.resolve, SCOPE, WHY, "A", "review", True, "")
        self.reject(self.r.resolve, "another", WHY, "A", "review", True, "Checked.")
        self.reject(self.r.resolve, SCOPE, WHY.upper(), "A", "review", True, "Checked.")
        self.reject(self.r.resolve, SCOPE, WHY, "A", "review", 1, "Checked.")
        self.step(self.r.resolve, SCOPE, WHY, "A", "review", True, "Checked.")
        self.assertEqual(self.v["after"], list("ABC"))
        self.assertEqual(self.v["rows"][0]["evidence"], {"review": True})

    def test_unknown_and_later_evidence_do_not_dispose_of_a_dispute(self):
        self.challenge()
        self.step(self.r.dispute, OWNER, "A", "Please check the custody terms.")
        self.answer("A", True)
        self.answer("A", False, "second")
        self.assertEqual(self.v["rows"][0]["fact"], "disputed")
        self.assertEqual(self.v["rows"][0]["evidence"], {"desk": True, "second": False})
        self.challenge("retain")
        self.assertEqual(self.v["rows"][0]["fact"], "disputed")
        self.step(self.r.resolve, SCOPE, WHY, "A", "independent", True, "Local copy confirmed.")
        self.assertIsNone(self.v["rows"][0]["dispute"])

    def test_withdrawal_reopens_and_requires_new_assent_after_repair(self):
        self.complete()
        self.step(self.r.adopt, OWNER)
        old = self.v["version"]
        self.answer("B", None)
        self.assertEqual(self.v["held"], ["B"])
        self.assertFalse(self.v["active"])
        self.reject(self.r.at_use, OWNER, version=old)
        self.reject(self.r.at_use, OWNER)
        self.answer("B", True)
        self.assertTrue(self.v["can_adopt"])
        self.reject(self.r.adopt, OWNER, version=old)
        self.reject(self.r.at_use, OWNER)
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.v["active"], ["B", "C"])

    def test_refresh_even_when_membership_stays_the_same(self):
        self.complete("retain")
        first = self.v["version"]
        self.answer("C", False)
        self.assertEqual(self.v["after"], ["B"])
        self.reject(self.r.adopt, OWNER, version=first)
        self.step(self.r.adopt, OWNER)
        self.answer("C", False)
        self.assertEqual(self.v["state"], "pending")
        self.assertTrue(self.v["can_adopt"])
        self.assertFalse(self.v["active"])

    def test_eligibility_survives_revision_and_undo(self):
        self.complete()
        old = self.v["version"]
        self.step(self.r.eligibility, SCOPE, "B", False, "Service closed.")
        self.reject(self.r.adopt, OWNER, version=old)
        self.step(self.r.adopt, OWNER)
        self.assertEqual(self.v["active"], ["C"])
        self.assertEqual(self.v["rows"][1]["reason"], "ineligible")
        self.step(self.r.undo, OWNER)
        self.assertEqual(self.v["active"], ["A"])
        self.assertEqual(self.v["state"], "original")
        self.assertIsNone(self.v["question"])
        self.assertTrue(all(r["evidence"] == {} for r in self.v["rows"]))
        self.assertEqual(self.v["history"][0]["active"], ["A", "B"])
        self.assertEqual(self.v["history"][-2]["active"], ["C"])
        self.reject(self.r.undo, OWNER)

    def test_same_inquiry_cannot_be_replayed_on_a_fresh_instance(self):
        other = make()
        old = self.v["version"]
        self.complete()
        self.assertNotEqual(other.preview()["version"], old)
        with self.assertRaises(ValueError):
            other.challenge(OWNER, WHY, "retain", version=old)
        self.assertEqual(other.preview()["active"], ["A", "B"])
        self.reject(self.r.adopt, OWNER, version=other.preview()["version"])

    def test_wrong_owner_scope_or_item_leaves_everything_intact(self):
        self.complete()
        for method, args in [
            (self.r.challenge, (WHY, "replace")),
            (self.r.dispute, ("B", "Check again.")),
            (self.r.adopt, ()),
            (self.r.undo, ()),
            (self.r.at_use, ()),
        ]:
            self.reject(method, "model", *args)
        self.reject(self.r.attest, "different", WHY, "A", "desk", False)
        self.reject(self.r.attest, SCOPE, WHY, "Z", "desk", False)
        self.reject(self.r.eligibility, "different", "A", True, "Confirmed.")
        self.reject(self.r.eligibility, SCOPE, "Z", False, "Closed.")

    def test_data_are_detached_and_serializable(self):
        items = gallery()
        other = Revision(SCOPE, OWNER, items, ORIGINAL)
        items[0]["proxy"] = False
        self.assertEqual(other.preview()["active"], ["A", "B"])
        self.complete()
        v = self.v
        fresh = self.r.preview()
        self.assertEqual(json.loads(json.dumps(v)), fresh)
        v["rows"][1]["evidence"]["desk"] = False
        v["history"][0]["active"].clear()
        v["history"][-1]["detail"]["source"] = "model"
        v["after"].clear()
        self.assertEqual(self.r.preview(), fresh)

    def test_wrong_mode_and_malformed_inputs(self):
        for mode in (None, "switch", "", 1):
            self.reject(self.r.challenge, OWNER, WHY, mode)
        for invalid in (None, "", " ", "x" * 101, "End ", "A\nB", "a\u202eb"):
            self.reject(self.r.challenge, OWNER, invalid, "retain")
        self.reject(self.r.dispute, OWNER, "A", "Ask.")
        self.challenge()
        for i in ("1", 0, 1, [], {}):
            self.reject(self.r.attest, SCOPE, WHY, "A", "desk", i)
            self.reject(self.r.eligibility, SCOPE, "A", i, "Check.")
        self.reject(self.r.attest, SCOPE, WHY, "A", "", True)

    def test_bad_rosters(self):
        a = gallery()[0]
        for rows in (
            [],
            [a, a],
            [dict(a, eligible=1)],
            [dict(a, proxy=1)],
            [dict(a, answer=True)],
            [dict(a, title="")],
            [dict(a, id=str(k)) for k in range(257)],
        ):
            with self.assertRaises(ValueError):
                make(rows)

    def test_concurrent_confirmation_and_correction_cannot_both_commit(self):
        self.complete()
        version = self.v["version"]
        gate = Barrier(2)

        def change(call):
            gate.wait(timeout=5)
            try:
                call()
            except ValueError as e:
                self.assertEqual(str(e), "stale_version")
                return 0
            return 1

        actions = [
            lambda: self.r.adopt(OWNER, version=version),
            lambda: self.r.attest(SCOPE, WHY, "C", "desk", False, version=version),
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(change, actions)), 1)
        now = self.r.preview()
        if now["state"] == "adopted":
            # A stale report must be reconciled by the host before more use.
            now = self.r.attest(SCOPE, WHY, "C", "desk", False, version=now["version"])
        self.assertFalse(now["active"])
        self.assertEqual(now["after"], ["B"])

    def test_all_single_row_combinations(self):
        for eligible, proxy, mode, answer in product(
            (False, True), (False, True), ("replace", "retain"), (False, True, None)
        ):
            row = dict(id="desk", title="Desk", eligible=eligible, proxy=proxy)
            r = make([row])
            v = r.challenge(OWNER, WHY, mode, version=r.preview()["version"])
            if answer is not None:
                v = r.attest(SCOPE, WHY, "desk", "source", answer, version=v["version"])
            candidate = eligible and (proxy or mode == "replace")
            self.assertEqual(bool(v["held"]), candidate and answer is None)
            self.assertEqual(bool(v["after"]), candidate and answer is True)
            self.assertEqual(bool(v["before"]), eligible and proxy)
            self.assertEqual(v["can_adopt"], not bool(v["held"]))

    def test_factual_challenge_survives_undo_but_old_reports_do_not(self):
        self.complete()
        self.step(self.r.dispute, OWNER, "B", "Please check.")
        self.step(self.r.undo, OWNER)
        self.assertEqual(self.v["active"], ["A", "B"])
        self.assertIsNone(self.v["rows"][1]["dispute"])
        self.challenge()
        self.assertEqual(self.v["rows"][1]["dispute"], "Please check.")
        self.assertTrue(all(row["evidence"] == {} for row in self.v["rows"]))
        self.step(self.r.resolve, SCOPE, WHY, "B", "examiner", True, "Confirmed in person.")
        self.step(self.r.undo, OWNER)
        self.challenge()
        self.assertIsNone(self.v["rows"][1]["dispute"])
        self.assertEqual(self.v["rows"][1]["fact"], "unknown")

    def test_outstanding_disputes_are_exact_question_specific_and_local(self):
        self.complete()
        self.step(self.r.dispute, OWNER, "C", "Check C.")
        self.step(self.r.challenge, OWNER, WHY.upper(), "replace")
        self.assertIsNone(self.v["rows"][2]["dispute"])
        self.step(self.r.dispute, OWNER, "D", "Check D.")
        self.challenge("retain")
        self.assertIsNone(self.v["rows"][3]["dispute"])
        self.assertEqual(self.v["rows"][2]["fact"], "disputed")
        self.assertEqual(self.v["rows"][2]["reason"], "proxy")
        self.assertEqual(self.v["rows"][2]["evidence"], {})
        self.challenge("replace")
        self.assertEqual(self.v["rows"][2]["reason"], "disputed")
        self.step(self.r.challenge, OWNER, WHY.upper(), "retain")
        self.assertEqual(self.v["rows"][3]["dispute"], "Check D.")
        fresh = make()
        v = fresh.challenge(OWNER, WHY, "replace", version=fresh.preview()["version"])
        self.assertTrue(all(row["dispute"] is None for row in v["rows"]))

    def test_limited_concurrent_sources_and_replacement(self):
        self.challenge()
        for i in range(32):
            self.answer("A", True, f"source {i}")
        self.reject(self.r.attest, SCOPE, WHY, "A", "extra", True)
        self.answer("A", False, "source 1")
        self.assertEqual(self.v["rows"][0]["fact"], "conflict")
        self.answer("A", None, "source 1")
        self.answer("A", True, "extra")
        self.assertEqual(self.v["rows"][0]["fact"], "yes")
