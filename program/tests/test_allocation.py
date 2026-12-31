"""Independent checks of capacity, evidence and the boundary of a reserve plan."""

import unittest
from copy import deepcopy
from itertools import permutations, product

from judgment_guard.allocation import allocate


class AllocationTest(unittest.TestCase):
    def test_competing_promises_and_repair(self):
        offers = {"A": ["X"], "B": ["X"], "C": ["Y", "Z"]}
        jobs, slots = ["A", "B", "C"], ["X", "Y", "Z"]
        saved = deepcopy(offers)
        r = allocate(jobs, slots, eligible=offers, complete=True)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["assignment"], {})
        self.assertEqual(r["maximum"], 2)
        self.assertEqual(r["shortfall"], 1)
        self.assertEqual(r["bottleneck"], {"jobs": ["A", "B"], "slots": ["X"]})
        self.assertEqual(saved, offers)
        offers["B"].append("Y")
        repaired = allocate(jobs, slots, eligible=offers, complete=True)
        self.assertEqual(repaired["assignment"], {"A": "X", "B": "Y", "C": "Z"})
        self.assertFalse(repaired["survives_one"])

    def test_reassign_tentative_match_without_order_dependence(self):
        eligible = {"A": ["X", "Y"], "B": ["X"], "C": ["Z"]}
        for jobs in permutations("ABC"):
            for slots in permutations("XYZ"):
                result = allocate(jobs, slots, eligible=eligible, complete=True)
                self.assertEqual(result["status"], "feasible")
                self.assertEqual(result["assignment"], {"A": "Y", "B": "X", "C": "Z"})

    def test_rematch_after_one_early_loss(self):
        relation = {"A": ["W", "X"], "B": ["X", "Y"], "C": ["Y", "Z"]}
        r = allocate(tuple("ABC"), tuple("WXYZ"), eligible=relation, complete=True)
        self.assertTrue(r["survives_one"])
        self.assertEqual(set(r["losses"]), set("WXYZ"))
        self.assertEqual(r["losses"]["W"]["assignment"], {"A": "X", "B": "Y", "C": "Z"})
        self.assertEqual(r["losses"]["Z"]["assignment"], {"A": "W", "B": "X", "C": "Y"})
        for gone, outcome in r["losses"].items():
            self.assertNotIn(gone, outcome["assignment"].values())

    def test_incomplete_sources_and_empty_register(self):
        trials = [
            ([], [], {}, True, "empty"),
            ([], [], {}, False, "unresolved"),
            (["A"], ["X"], {"A": ["X"]}, False, "unresolved"),
            (["A"], [], {}, True, "unresolved"),
        ]
        for jobs, slots, records, complete, expected in trials:
            row = allocate(jobs, slots, eligible=records, complete=complete)
            self.assertEqual(row["status"], expected)
            self.assertEqual(row["assignment"], {})
            self.assertIsNone(row["bottleneck"])
            self.assertIsNone(row["maximum"])
            self.assertIsNone(row["survives_one"])
        r = allocate(["A"], [], eligible={"A": []}, complete=True)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["bottleneck"], {"jobs": ["A"], "slots": []})
        self.assertFalse(r["survives_one"])

    def test_declared_bounds_and_invalid_identifiers(self):
        ids = [str(i) for i in range(32)]
        extra = ids + ["extra"]
        r = allocate(ids, ids, eligible={j: ids for j in ids}, complete=True)
        self.assertEqual(r["maximum"], 32)
        self.assertFalse(r["survives_one"])
        trials = [
            (extra, ids, {}, True),
            (ids, extra, {}, True),
            ([""], [], {}, True),
            (["A", "A"], [], {}, True),
            (["A"], ["X", "X"], {}, True),
            (["A"], ["X"], {"A": ["X", "X"]}, True),
            (["A"], ["X"], {"A": ["Y"]}, True),
            (["A"], ["X"], {"B": []}, True),
            (["A"], ["X"], {"A": None}, True),
            (["A"], ["X"], {"A": ["X"]}, 1),
            (["A"], ["X"], {"A": ["X"]}, None),
            (["A"], ["X"], {"A": ["X"]}, "false"),
        ]
        for jobs, slots, offers, complete in trials:
            with self.assertRaises(ValueError):
                allocate(jobs, slots, eligible=offers, complete=complete)

    def test_all_three_by_three_graphs_against_permutations(self):
        jobs = tuple("ABC")
        slots = tuple("XYZ")
        feasible = 0
        for entries in product((False, True), repeat=9):
            rows = {
                j: [s for n, s in enumerate(slots) if entries[3 * k + n]]
                for k, j in enumerate(jobs)
            }
            r = allocate(jobs, slots, eligible=rows, complete=True)
            cap = max(
                sum(s in rows[j] for j, s in zip(jobs, p, strict=True)) for p in permutations(slots)
            )
            self.assertFalse(r["survives_one"])
            self.assertEqual(r["maximum"], cap)
            self.assertEqual(r["shortfall"], 3 - cap)
            if cap == 3:
                assignment = r["assignment"]
                self.assertEqual(set(assignment.values()), set(slots))
                self.assertTrue(all(assignment[k] in rows[k] for k in jobs))
                feasible += 1
            else:
                self.assertEqual(r["assignment"], {})
                witness = r["bottleneck"]
                linked = {s for k in witness["jobs"] for s in rows[k]}
                self.assertEqual(set(witness["slots"]), linked)
                self.assertEqual(len(witness["jobs"]) - len(linked), 3 - cap)
        self.assertEqual(feasible, 247)
