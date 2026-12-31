"""The adapter is checked against the complete new forms and an invalid input grid."""

import json
import unittest
from pathlib import Path
from itertools import product
from judgment_guard.permissions import permission


class PermissionTest(unittest.TestCase):
    def test_grant_polarity(self):
        for name, entry, expected in (
            ("allowed", "Yes", True),
            ("allowed", "No", False),
            ("blocked", "No", True),
            ("blocked", "Yes", False),
        ):
            self.assertIs(permission(meaning=name, entry=entry), expected)

    def test_unknown_means_neither_a_grant_nor_a_refusal(self):
        for name, entry in product(
            ("allowed", "blocked", "", None, [], True, "Allowed", "open", "blocked "),
            ("Yes", "No", "yes", "No ", None, 1, False, {}),
        ):
            if name not in ("allowed", "blocked") or entry not in ("Yes", "No"):
                self.assertIsNone(permission(meaning=name, entry=entry))

    def test_new_records(self):
        doc = Path(__file__).resolve().parents[1] / "experiment" / "earlier_records" / "inputs" / "transfer.json"
        records = json.loads(doc.read_text())
        count = 0
        for record in records:
            if record["condition"] != "full":
                continue
            role = record["query"]
            start = {"show": "Showing ", "offer": "Sending "}[role]
            (key,) = [k for k in record["parts"] if k.startswith(start)]
            columns = key.strip().removesuffix(".").split()
            self.assertEqual(columns[-2], record["form"] + ":")
            self.assertIs(
                permission(meaning=record["form"], entry=columns[-1]), record[role] == "Yes"
            )
            count += 1
        self.assertEqual(count, 64)
