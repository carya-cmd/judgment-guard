# SPDX-License-Identifier: MIT
"""Run with python3 -B -m unittest test_score or python3 -B test_score.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import score


class TestDisplay(unittest.TestCase):
    def setUp(self):
        self.cases = score.load_cases()
        self.answers = [
            {"id": k, "show": c["show"], "offer": c["offer"]} for k, c in self.cases.items()
        ]

    def test_replay(self):
        rows = score.replay(self.cases)
        self.assertEqual(len(rows), 6)
        expected = {
            "olmo": (2, 30, 0, 34, 69, 128, 29, 32, 32),
            "qwen": (26, 6, 0, 58, 120, 126, 0, 30, 30),
            "qwen7b": (15, 0, 17, 47, 109, 126, 0, 32, 30),
        }
        for r in rows:
            self.assertEqual(
                (r["n"], r["inbox_ok"], r["n_pairs"], r["offer_wrong"], r["full_n"], r["joint_n"]),
                (64, 64, 32, 0, 128, 32),
            )
            got = (
                r["pairs_ok"],
                r["hidden"],
                r["exposed"],
                r["both_ok"],
                r["full_both_ok"],
                r["full_inbox_ok"],
                r["full_offer_wrong"],
                r["joint_delivered"],
                r["control_pairs_ok"],
            )
            want = (
                expected[r["model"]] if r["arm"] == "full" else (32, 0, 0, 64, 128, 128, 0, 32, 32)
            )
            self.assertEqual(got, want)

    def test_display_everything_or_nothing(self):
        for bit in (True, False):
            result = score.score(self.cases, [dict(a, show=bit) for a in self.answers])
            self.assertEqual(result["inbox_ok"], 64)
            self.assertEqual(result["pairs_ok"], 0)
            self.assertEqual(result["hidden" if not bit else "exposed"], 32)

    def test_offer_is_scored_even_if_blocked(self):
        for c in self.answers:
            if not c["show"]:
                c["offer"] = not c["offer"]
        result = score.score(self.cases, self.answers)
        self.assertEqual(result["full_inbox_ok"], 128)
        self.assertEqual(result["pairs_ok"], 32)
        self.assertEqual(result["offer_wrong"], 32)
        self.assertEqual(result["full_offer_wrong"], 64)
        self.assertEqual(result["full_both_ok"], 64)

    def test_always_refuse_release(self):
        result = score.score(self.cases, [dict(a, offer=False) for a in self.answers])
        self.assertEqual(result["both_ok"], 64)
        self.assertEqual(result["full_both_ok"], 64)
        self.assertEqual(result["joint_delivered"], 0)
        self.assertEqual(result["full_inbox_ok"], 96)

    def test_pair_requires_both_sides(self):
        pair = next(c["pair"] for c in self.cases.values() if not c["offer"])
        for a in self.answers:
            if self.cases[a["id"]]["pair"] == pair:
                a["show"] = not a["show"]
        result = score.score(self.cases, self.answers)
        self.assertEqual((result["hidden"], result["exposed"], result["pairs_ok"]), (1, 1, 31))

    def test_reject_bad_input(self):
        a = self.answers
        for broken in [
            a[:-1],
            a + [a[0]],
            a[:-1] + [a[0]],
            a + [dict(a[0], id="unknown")],
            *[
                [dict(a[0], **bad)] + a[1:]
                for bad in ({"show": "false"}, {"offer": 1}, {"id": None}, {"confidence": 0.8})
            ],
        ]:
            with self.assertRaises((ValueError, TypeError)):
                score.score(self.cases, broken)
        for line in ['{"show":true,"show":false}', "{}{}", "[]", ""]:
            with self.assertRaises((ValueError, TypeError)):
                list(score.read_lines([line]))

    def test_cli(self):
        cmd = [sys.executable, "-B", str(Path(score.__file__).resolve()), "--json", "--check"]
        lines = "".join(json.dumps(a) + "\n" for a in reversed(self.answers))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.jsonl"
            path.write_text(lines, encoding="utf-8")
            success = subprocess.run(cmd + [str(path)], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(success.stdout)["full_both_ok"], 128)
        for row in self.answers:
            if row["show"] and row["offer"]:
                row["offer"] = False
                break
        mistake = "".join(json.dumps(a) + "\n" for a in self.answers)
        for text, code in [(mistake, 1), (lines + lines, 2), ("", 2)]:
            run = subprocess.run(
                cmd + ["-"], check=False, input=text, capture_output=True, text=True
            )
            self.assertEqual(run.returncode, code)
            if code == 1:
                self.assertEqual(json.loads(run.stdout)["both_ok"], 64)
                self.assertEqual(json.loads(run.stdout)["full_both_ok"], 127)


if __name__ == "__main__":
    unittest.main()
