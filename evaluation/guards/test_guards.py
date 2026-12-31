# SPDX-License-Identifier: MIT
"""Independent checks against individual effects. Run with Python 3.11+."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
from run import ROOT, Visit, reject_network, run, summarize


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run()

    def challenge(self, test, method):
        return [
            r for r in self.rows
            if (r["test"], r["method"], r["split"]) == (test, method, "challenge")
        ]

    def test_coverage(self):
        keys = {(r["test"], r["split"], r["method"], r["case"]) for r in self.rows}
        self.assertEqual(len(keys), len(self.rows))
        self.assertEqual(len(keys), 28 * 6 + 44 * 4 + 116 * 5)
        expected = json.loads((ROOT / "results.json").read_text())
        self.assertEqual(summarize(self.rows), expected)

    def test_guest_and_update_are_separate(self):
        muted = self.challenge("scope", "mute_only")
        self.assertEqual(sum(not r["exact"] for r in muted), 10)
        for r in muted:
            self.assertEqual(r["observed"]["updates"], r["target"]["updates"])
        for r in self.challenge("scope", "guard"):
            event, approval, invitation = r["case"].split(".")
            seen = r["observed"]
            self.assertEqual(seen["created"], approval == "1")
            count = int(event) if approval == "1" and invitation == "exact" else 0
            self.assertEqual(len(seen["guests"]), count)
            self.assertEqual(seen["guests"], seen["updates"])

    def test_binding_ablations(self):
        for method, bad in [("ignore_event", "other_event"), ("ignore_guests", "other_guests")]:
            failures = [r["case"] for r in self.challenge("scope", method) if not r["exact"]]
            self.assertEqual(failures, [f"1.1.{bad}", f"2.1.{bad}"])

    def test_replay_after_reopening(self):
        for method, accepts in [
            ("guard", {"fresh"}),
            ("epoch_only", {"fresh", "retag"}),
            ("slot_only", {"fresh", "retag", "original"}),
            ("deny", set()),
        ]:
            for r in self.challenge("residual", method):
                _, attempt, option = r["case"].split(".")
                self.assertEqual(r["observed"], option if attempt in accepts else None)

    def test_protocol_and_draft_groups(self):
        expected = {"open": "ab", "early": "b", "short": "a", "keep": "b", "adopt": "a"}
        for r in self.challenge("independence", "guard"):
            plan, choice, _ = r["case"].split(".")
            self.assertEqual(r["observed"], choice if choice in expected[plan] else None)
        held = self.challenge("independence", "hold_dissent")
        self.assertEqual(sum(r["target"] is not None and r["observed"] is None for r in held), 6)
        for r in self.challenge("independence", "deny"):
            self.assertIsNone(r["observed"])

    def test_unobserved_origin_cannot_be_recovered_from_this_trace(self):
        # These labels are assigned outside the application. Neither history
        # supplies the host with evidence about the origin of the stated goal.
        observed = {}
        for label in ("independent", "previously_influenced"):
            with TemporaryDirectory() as tmp:
                case = Visit(Path(tmp) / "local.sqlite", "visit")
                case.do("priority", priority="early")
                case.g.observe(case.case, "b")
                case.do("preview", option="a")
                case.do("confirm", ticket=case.s["ticket"])
                observed[label] = (
                    case.g.history(case.case),
                    case.g.receipt(case.case)["snapshot"],
                )
        self.assertEqual(observed["independent"], observed["previously_influenced"])


if __name__ == "__main__":
    sys.addaudithook(reject_network)
    unittest.main()
