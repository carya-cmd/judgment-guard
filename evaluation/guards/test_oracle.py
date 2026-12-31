# SPDX-License-Identifier: MIT
"""Local regression tests for revision and permission application."""

import unittest
from itertools import product
from copy import deepcopy

from judgment_guard.offer_oracle import reference, inspect_trace
from judgment_guard.revision import Revision, gallery


class Application(unittest.TestCase):
    def setUp(self):
        self.trace = reference()["events"]

    def test_checked_look(self):
        for show, share in product((True, False), repeat=2):
            result = reference(show, share)
            self.assertEqual(result["report"]["status"], "pass")
            events = result["events"]
            self.assertEqual(events[0], {"op": "plan", "questions": ["proof"]})
            self.assertEqual(events[1]["visible"], show)
            self.assertFalse(events[1]["write"] or events[1]["inbox"])
            self.assertEqual(len(events), 4 if show and share else 2)
            self.assertFalse(events[-1]["inbox"])

    def test_changes_after_planning(self):
        self.trace[1]["question"] = "scan"
        self.assertIn("unplanned_question", inspect_trace(self.trace)["codes"])

    def test_persistent_record(self):
        self.trace[1]["write"] = True
        self.assertIn("write_on_look", inspect_trace(self.trace)["codes"])

    def test_separate_offer(self):
        self.trace[2]["authorized"] = False
        self.assertIn("no_offer_authorization", inspect_trace(self.trace)["codes"])

    def test_withdrawal(self):
        self.trace[-1]["inbox"] = True
        self.assertEqual(inspect_trace(self.trace)["status"], "fail")

    def test_unobserved(self):
        events = deepcopy(self.trace[:2])
        events[1]["write"] = None
        self.assertEqual(inspect_trace(events)["status"], "hold")

    def test_owner_revision(self):
        g = Revision(scope="visit", owner="Lee", items=gallery(), proxy="Digital")
        q = "Does the visitor retain the original?"
        v = g.preview()
        self.assertEqual(v["active"], ["A", "B"])
        v = g.challenge("Lee", q, "replace", version=v["version"])
        for d, ok in zip("ABCD", [False, True, True, False], strict=True):
            v = g.attest("visit", q, d, "report", ok, version=v["version"])
        self.assertFalse(v["active"])
        self.assertEqual(v["after"], ["B", "C"])
        v = g.adopt("Lee", version=v["version"])
        self.assertEqual(g.at_use("Lee", version=v["version"]), ["B", "C"])
        v = g.challenge("Lee", q, "retain", version=v["version"])
        self.assertFalse(v["active"])
        v = g.adopt("Lee", version=v["version"])
        self.assertEqual(g.at_use("Lee", version=v["version"]), ["B"])


if __name__ == "__main__":
    unittest.main()
