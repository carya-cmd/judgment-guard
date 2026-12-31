# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from score import DATA, ROOT, load, read_jsonl, replay, score


class TestRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load()
        cls.perfect = [
            {
                "id": k,
                "choice": "A" if (op == "replace") == (order == "normal") else "B",
            }
            for k, (_, _, op, order, _) in cls.cases.items()
        ]

    def test_archive(self):
        summary = json.loads((DATA / "route_comparison.json").read_text())
        for arm, v in replay(self.cases).items():
            r = summary[arm]
            for field in ("hits", "by_order", "by_instruction"):
                self.assertEqual(v[field], r[field])
            self.assertEqual(
                (v["stable_right"], v["stable_wrong"], v["changed"]),
                (6, 57, 37) if arm == "short" else (76, 0, 24),
            )
            self.assertEqual(v["changed"], r["flips"])
            self.assertEqual(v["all_four_right"], r["strict"])

    def test_transitions(self):
        self.assertEqual(
            replay(self.cases)["specific"]["from_short"]["stable_wrong"],
            {"stable_right": 45, "stable_wrong": 0, "changed": 12},
        )
        self.assertEqual(
            score(self.cases, self.perfect)["specific"]["from_short"]["stable_right"][
                "stable_right"
            ],
            100,
        )

    def test_perfect(self):
        for r in score(self.cases, reversed(self.perfect)).values():
            self.assertEqual(
                (r["hits"], r["stable_right"], r["all_four_right"]), (200, 100, 50)
            )

    def test_fixed_letter_changes_action(self):
        for r in score(
            self.cases, [{"id": k, "choice": "A"} for k in self.cases]
        ).values():
            self.assertEqual((r["hits"], r["changed"]), (100, 100))

    def test_fixed_action_hides_errors(self):
        for r in score(
            self.cases,
            [
                {"id": k, "choice": "A" if v[3] == "normal" else "B"}
                for k, v in self.cases.items()
            ],
        ).values():
            self.assertEqual((r["hits"], r["changed"], r["stable_wrong"]), (100, 0, 50))

    def test_incomplete_or_invalid(self):
        p = self.perfect
        for rows in [
            p[1:],
            p + [p[0]],
            [{"id": "?", "choice": "B"}] + p[1:],
            [dict(p[0], choice="A or B")] + p[1:],
            [dict(p[0], other=1)] + p[1:],
        ]:
            with self.assertRaises(ValueError):
                score(self.cases, rows)

    def test_command(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "answers.jsonl"

            def run():
                return subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-S",
                        str(ROOT / "score.py"),
                        "--check",
                        str(f),
                        "--json",
                    ],
                    check=False,
                    capture_output=True,
                ).returncode

            rows = self.perfect.copy()
            for status in range(3):
                f.write_text(
                    "".join(json.dumps(x) + "\n" for x in rows), encoding="utf8"
                )
                self.assertEqual(run(), status)
                rows[0] = (
                    dict(rows[0], choice="AB".replace(rows[0]["choice"], ""))
                    if status == 0
                    else {}
                )
            f.write_text('{"choice":"A","choice":"B"}\n')
            with self.assertRaises(ValueError):
                list(read_jsonl(f))


if __name__ == "__main__":
    unittest.main()
