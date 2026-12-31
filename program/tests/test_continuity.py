"""Portable replay of the two standby tables and boundary checks."""

import csv
import unittest
from itertools import product
from pathlib import Path

from judgment_guard.continuity import plan

HERE = Path(__file__).resolve().parent / "fixtures"
SCOPES = {"E": ["emboss"], "F": ["foil"], "D": ["emboss", "foil"]}
CODES = {tuple(v): k for k, v in SCOPES.items()}


def run_profile(profile, slots, loss):
    offers = {}
    for provider, offer in zip("ABC", profile):
        allowed = {"N": "", "E": "E", "F": "F", "S": "EF", "D": "EFD", "?": "EF"}[offer]
        offers[provider] = {"agreed": [SCOPES[k] for k in allowed]}
        if offer == "?":
            offers[provider]["pending"] = [SCOPES["D"]]
    return plan(SCOPES["D"], offers, slots=slots, excluded=[], one_exit=bool(loss))


class StandbyTables(unittest.TestCase):
    def verify(self, profile, slots, loss, state, minimum, expected):
        r = run_profile(profile, slots, loss)
        self.assertEqual(r["status"], state)
        self.assertEqual(r["slots_used"], int(minimum) if minimum else None)
        if not expected:
            self.assertEqual(r["reservations"], {})
            self.assertIsNone(r["uncalled"])
            return
        setup = r["reservations"]
        code = "".join(CODES[tuple(setup[p])] if p in setup else "-" for p in "ABC")
        self.assertEqual(code, expected)
        self.assertEqual(r["uncalled"], len(setup) - 1)
        # Check the witness by removing each person rather than counting providers.
        for gone in "-ABC" if loss else "-":
            for finish in SCOPES["D"]:
                self.assertTrue(any(k != gone and finish in s for k, s in setup.items()))
        self.assertLessEqual(len(setup), slots)

    def test_complete(self):
        seen = set()
        with (HERE / "standby_profiles.csv").open(encoding="utf8", newline="") as f:
            for r in csv.DictReader(f):
                key = r["profile"], int(r["slots"]), int(r["loss"])
                with self.subTest(key=key):
                    self.assertNotIn(key, seen)
                    seen.add(key)
                    self.verify(
                        *key, "ready" if r["late"] == "1" else "blocked", r["minimum"], r["plan"]
                    )
        profiles = map("".join, product("NEFSD", repeat=3))
        self.assertEqual(seen, set(product(profiles, (1, 2, 3), (0, 1))))

    def test_partial(self):
        seen = set()
        with (HERE / "standby_unknown.csv").open(encoding="utf8", newline="") as f:
            for r in csv.DictReader(f):
                p, slots, loss = r["profile"], int(r["slots"]), int(r["loss"])
                with self.subTest(profile=p, slots=slots, loss=loss):
                    self.assertNotIn((p, slots, loss), seen)
                    seen.add((p, slots, loss))
                    self.verify(p, slots, loss, r["state"], r["minimum"], r["plan"])
                    self.verify(
                        p.replace("?", "D"),
                        slots,
                        loss,
                        "ready" if r["D_plan"] else "blocked",
                        r["D_minimum"],
                        r["D_plan"],
                    )
        profiles = ("".join(p) for p in product("NEFSD?", repeat=3) if p.count("?") == 1)
        self.assertEqual(seen, set(product(profiles, (1, 2, 3), (0, 1))))


class Boundaries(unittest.TestCase):
    def test_exclusion_and_loss_are_separate(self):
        names = ["audio", "large print", "braille"]
        offers = {
            "Lee": {"agreed": [names]},
            "Kim": {"agreed": [names]},
            "Dana": {"agreed": [["braille", "audio"]]},
            "Ren": {"agreed": [["large print"]]},
        }
        r = plan(names, offers, slots=3, excluded=["Lee"], one_exit=True)
        self.assertEqual(r["slots_used"], 3)
        self.assertEqual(r["uncalled"], 2)
        self.assertNotIn("Lee", r["reservations"])
        self.assertEqual(
            plan(names, offers, slots=2, excluded=["Lee"], one_exit=True)["status"], "blocked"
        )

    def test_budget_exhaustion_does_not_rule_out_a_plan(self):
        offers = {"A": {"agreed": [["x", "y"]]}, "B": {"agreed": [["x"]]}}
        for n, reason in [(1, "search_limit"), (2, "confirmed_offers")]:
            r = plan(["x", "y"], offers, slots=1, excluded=[], limit=n)
            self.assertEqual(r["reason"], reason)
            self.assertEqual(r["checked"], n)
        self.assertEqual(plan(["x", "y"], offers, slots=0, excluded=[])["status"], "blocked")

    def test_no_permission_from_uncertain_terms(self):
        r = plan(["x"], {"A": {"agreed": [], "pending": [["x"]]}}, slots=1, excluded=[])
        self.assertEqual(
            (r["status"], r["reason"], r["reservations"]), ("open", "pending_permission", {})
        )
        self.assertEqual(run_profile("SNN", 3, 0)["status"], "blocked")

    def test_invalid_registers(self):
        for terms in [
            {},
            {"agreed": [["x"]], "pending": [["x"]]},
            {"agreed": ["x"]},
            {"agreed": [["x", "x"]]},
            {"agreed": [["y"]]},
            {"agreed": [], "ready": True},
        ]:
            with self.assertRaises(ValueError):
                plan(["x"], {"A": terms}, slots=1, excluded=[])
        for args in [{"slots": True}, {"one_exit": 1}, {"limit": 0}, {"excluded": ["typo"]}]:
            with self.assertRaises(ValueError):
                plan(["x"], {}, **dict({"slots": 1, "excluded": []}, **args))


if __name__ == "__main__":
    unittest.main()
