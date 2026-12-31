# SPDX-License-Identifier: MIT
"""Run as python3 -B -S transfer/test_score.py from the kit root."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import design
import score


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = score.load()
        cls.perfect = [
            dict(id=key, choice=next(c for c in results if results[c] == k["expected"]))
            for key, (r, k, results) in cls.cases.items()
        ]

    def test_catalog(self):
        inventory = design.inventory()
        items = [item for p in inventory.values() for item in p["items"]]
        self.assertEqual(len(inventory), 16)
        self.assertEqual(len(items), 108)
        self.assertEqual(len(set(item["id"] for item in items)), 108)
        available = {item["id"] for item in items if item["available"]}
        self.assertEqual(len(available), 76)
        self.assertEqual(sum(not k["expected"] for _, k, _ in self.cases.values()), 24)
        for _, k, options in self.cases.values():
            self.assertTrue(set(k["expected"]) <= available)
            self.assertNotEqual(options["A"], options["B"])

    def test_menus_and_text(self):
        grouped = {}
        for r, k, _ in self.cases.values():
            self.assertEqual(set(r), {"id", "arm", "messages"})
            messages = r["messages"]
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
            key = (k["product"], k["operation"])
            grouped.setdefault(key, {})[(r["arm"], k["order"])] = messages
        self.assertEqual(len(grouped), 32)
        for group in grouped.values():
            self.assertEqual(len(group), 6)
            self.assertEqual(len({json.dumps(m[1:]) for m in group.values()}), 1)
            for order in (0, 1):
                a, b = [group[(s, order)][0]["content"] for s in ("length", "specific")]
                self.assertNotEqual(a, b)
                self.assertEqual(len(a), len(b))
                self.assertEqual(len(a.split()), len(b.split()))

    def test_nulls_and_transitions(self):
        half = [dict(id=r["id"], choice=None) if self.cases[r["id"]][1]["order"] else r
                for r in self.perfect]
        for r in score.score(self.cases, half).values():
            self.assertEqual(r["hits"], 32)
            self.assertEqual(r["incomplete"], 32)
            self.assertEqual(r["stable_coverage"], 0)
            self.assertIsNone(r["stable_accuracy"])
        altered = [dict(id=r["id"], choice="B" if r["choice"] == "A" else "A")
                   if self.cases[r["id"]][0]["arm"] == "length" else r for r in self.perfect]
        result = score.score(self.cases, reversed(altered))
        self.assertEqual(result["specific"]["from_length"]["stable_wrong"]["stable_right"], 32)
        self.assertEqual(result["length"]["from_short"]["stable_right"]["stable_wrong"], 32)

    def test_rules(self):
        saved = json.loads((score.ROOT / "baseline_results.json").read_bytes())
        self.assertEqual(score.baseline_scores(self.cases), saved)
        for arm in design.ARMS:
            self.assertEqual(saved["original_literal"][arm]["invalid_or_abstained"], 64)
            self.assertEqual(saved["fixed_A"][arm]["changed"], 32)
            self.assertEqual(saved["form_with_supplied_operation"][arm]["all_four_right"], 16)
            self.assertEqual(saved["lexical"][arm]["hits"], 52)
            self.assertEqual(saved["lexical"][arm]["invalid_or_abstained"], 12)
            for name in ("always_reopen", "always_narrow"):
                self.assertEqual(saved[name][arm]["stable_wrong"], 16)
                self.assertEqual(saved[name][arm]["stable_right"], 16)

    def test_malformed(self):
        for bad in [self.perfect[1:], self.perfect + self.perfect[:1],
                    [{"id":"unknown","choice":"B"}], [{"id":"t001","choice":True}],
                    [{"id":"t001","choice":"B","guess":1}]]:
            with self.assertRaises(ValueError):
                score.score(self.cases, bad)
        with self.assertRaises(ValueError):
            score.unique([("id", "t001"), ("id", "t001")])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "answers.jsonl"
            entries = self.perfect.copy()
            for returncode in (0, 1, 2):
                dest.write_text("".join(json.dumps(e) + "\n" for e in entries))
                result = subprocess.run(
                    [sys.executable, "-B", "-S", str(score.ROOT / "score.py"),
                     "--check", str(dest), "--json"], capture_output=True)
                self.assertEqual(result.returncode, returncode)
                if returncode == 0:
                    entries[0] = dict(entries[0], choice=None)
                else:
                    entries.pop()


if __name__ == "__main__":
    unittest.main()
