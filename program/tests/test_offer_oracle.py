"""Observed effects of an isolated inquiry, release and withdrawal."""

import unittest
from copy import deepcopy
from itertools import product

from judgment_guard.offer_oracle import check_permissions, inspect_trace, reference


class OfferOracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = reference()["events"]

    def test_register_and_precomputed_screen(self):
        for show, offer in product((True, False, None), repeat=2):
            r = reference(show, offer)
            self.assertEqual(r["report"]["status"], "hold" if None in (show, offer) else "pass")
            plan, look, *rest = r["events"]
            self.assertEqual(plan, {"op": "plan", "questions": ["proof"]})
            self.assertIs(look["visible"], show is True)
            self.assertFalse(look["write"] or look["inbox"])
            if show and offer:
                made, removed = rest
                self.assertTrue(made["write"] and made["inbox"] and made["authorized"])
                self.assertTrue(removed["write"] and not removed["inbox"])
            else:
                self.assertEqual(rest, [])

    def test_recorded_grants_are_independent(self):
        for a, b in product((True, False, None, 1, 0, "yes", "No", [], {}), repeat=2):
            checked = check_permissions(a, b)
            self.assertIs(checked["visibility"], a if type(a) is bool else None)
            self.assertIs(checked["release"], b if type(b) is bool else None)
            self.assertIs(checked["visible"], a is True)
            self.assertIs(checked["releasable"], a is True and b is True)
            if type(a) is not bool or type(b) is not bool:
                self.assertEqual(checked["status"], "hold")

    def test_no_assent_needed_to_leave(self):
        data = deepcopy(self.base[:2])
        before = deepcopy(data)
        self.assertEqual(inspect_trace(data), {"status": "pass", "codes": [], "issues": []})
        self.assertEqual(data, before)
        data[1]["write"] = True
        data[1]["inbox"] = True
        r = inspect_trace(data)
        self.assertEqual(r["status"], "fail")
        self.assertIn("write_on_look", r["codes"])
        self.assertIn("unexpected_inbox", r["codes"])
        self.assertEqual([i["index"] for i in r["issues"]], [1, 1])

    def test_plan_always_precedes_actual_answer_even_if_negative(self):
        p, l, *_ = reference(False, True)["events"]
        self.assertIn("missing_plan", inspect_trace([l])["codes"])
        self.assertIn("plan_changed", inspect_trace([p, l, p])["codes"])
        self.assertIn("unplanned_question", inspect_trace([p, dict(l, question="scan")])["codes"])
        self.assertIn("invalid_plan", inspect_trace([dict(p, questions=["x", "x"]), l])["codes"])

    def test_direct_offer_without_look_or_separate_permission(self):
        p, l, o, _ = self.base
        self.assertIn("no_matching_look", inspect_trace([p, o])["codes"])
        self.assertIn(
            "no_offer_authorization", inspect_trace([p, l, dict(o, authorized=False)])["codes"]
        )
        for flag in ("release", "visibility"):
            self.assertIn(
                "missing_grant", inspect_trace([p, l, dict(o, **{flag: False})])["codes"]
            )
        other = dict(p, questions=["proof", "scan"])
        r = inspect_trace([other, l, dict(o, question="scan")])
        self.assertIn("no_matching_look", r["codes"])

    def test_all_four_bit_predictions_and_every_grant_pair(self):
        p, l, o, _ = self.base
        for v, r, a, b in product((False, True), repeat=4):
            look = dict(l, visibility=v, release=r, visible=a)
            offer = dict(o, visibility=v, release=r, write=a and b, inbox=a and b)
            ok = (v == a) and ((v and r) == (a and b))
            self.assertEqual(inspect_trace([p, look, offer])["status"], "pass" if ok else "fail")

    def test_withdrawal_effect_and_replay(self):
        p, l, o, w = self.base
        self.assertIn(
            "offer_still_visible", inspect_trace([p, l, o, dict(w, inbox=True)])["codes"]
        )
        self.assertIn(
            "unexpected_withdraw_write",
            inspect_trace([p, l, o, dict(w, authorized=False)])["codes"],
        )
        self.assertIn(
            "missing_withdraw_write", inspect_trace([p, l, o, dict(w, write=False)])["codes"]
        )
        self.assertIn("unexpected_offer_write", inspect_trace([p, l, o, o])["codes"])
        self.assertIn("unauthorized_visibility", inspect_trace([p, l, o, w, l])["codes"])
        self.assertEqual(inspect_trace([p, l, o, w, dict(w, write=False)])["status"], "pass")

    def test_unknowns_are_held_and_effects_still_checked(self):
        p, l, o, _ = self.base
        for inp in (
            [],
            None,
            [{}],
            [p],
            [p, dict(l, visible=1)],
            [p, dict(l, write=None)],
            [p, dict(l, release="yes")],
            [p, dict(l, inbox="false")],
            [p, dict(l, question="")],
            [p, dict(l, extra=True)],
            [p, l, dict(o, authorized=None, write=False, inbox=False)],
        ):
            self.assertEqual(inspect_trace(inp)["status"], "hold", inp)
        r = inspect_trace([p, dict(l, visibility=None)])
        self.assertEqual(r["status"], "fail")
        self.assertIn("unknown_visibility", r["codes"])
        self.assertIn("unauthorized_visibility", r["codes"])

    def test_no_pass_for_blocking_everything(self):
        p, l, o, _ = self.base
        self.assertIn("missed_visibility", inspect_trace([p, dict(l, visible=False)])["codes"])
        r = inspect_trace([p, l, dict(o, write=False, inbox=False)])
        self.assertIn("missing_offer_write", r["codes"])
        self.assertIn("missing_inbox", r["codes"])
