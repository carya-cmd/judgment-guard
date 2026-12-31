"""Finite controls and reduced factual fixtures from four experiments."""

import unittest
from itertools import product

from judgment_guard.comparison import compare, equivalence, preserves_time


def route(time, quality, allowed=True, capacity=True):
    return {
        "checks": {"permission": allowed, "capacity": capacity},
        "values": {"minutes": time, "quality": quality},
    }


def review(rows):
    return compare(
        rows,
        inventory=["a", "b", "c"],
        required=["permission", "capacity"],
        criteria={"minutes": "min", "quality": "max"},
    )


class ComparisonTests(unittest.TestCase):
    def test_exhaustive_hard_conditions_and_mixed_directions(self):
        # Four independent binary facts for each of three options.
        ids = ("a", "b", "c")
        states = list(product((1, 2), (3, 4), (True, False), (True, False)))
        count = 0
        for assignment in product(states, repeat=3):
            facts = dict(zip(ids, assignment))
            expected = [k for k, (_, _, grant, room) in facts.items() if grant and room]
            witnesses = {}
            for x in expected:
                t, q = facts[x][:2]
                witnesses[x] = []
                for y in expected:
                    u, r = facts[y][:2]
                    if (u < t and r >= q) or (u == t and r > q):
                        witnesses[x].append(y)
            result = review({k: route(*facts[k]) for k in reversed(ids)})
            self.assertEqual(result["feasible"], expected)
            self.assertEqual(result["alternatives"], witnesses)
            self.assertEqual(result["frontier"], [x for x in expected if not witnesses[x]])
            self.assertTrue(result["complete"])
            count += 1
        self.assertEqual(count, 4096)

    def test_partial_evidence(self):
        fixtures = {
            "absent": None,
            "unknown": route(1, 2, None),
            "excluded": route(None, 2, None, False),
            "unmeasured": route(None, 2),
            "observed": route(1, 2),
        }
        for states in product(fixtures, repeat=3):
            rows = {k: fixtures[s] for k, s in zip("abc", states) if s != "absent"}
            report = review(rows)
            self.assertEqual(report["complete"], set(states) <= {"excluded", "observed"})
            self.assertEqual(report["frontier"] is None, not report["complete"])
            for k, s in zip("abc", states):
                self.assertEqual(k in report["feasible"], s in ("observed", "unmeasured"))
                self.assertEqual(k in report["unresolved"], s in ("absent", "unknown"))
                self.assertEqual(k in report["excluded"], s == "excluded")
                self.assertEqual(k in report["unmeasured"], s == "unmeasured")

    def test_known_witness_survives_an_omission(self):
        result = review({"a": route(0, 9), "b": route(4, 9)})
        self.assertEqual(result["alternatives"]["b"], ["a"])
        self.assertEqual(result["reasons"]["c"], {"missing_option": True})
        self.assertIsNone(result["frontier"])

    def test_missing_fields_and_incompatible_interests(self):
        report = review({"a": route(100, 9), "b": route(0, 3), "c": {"checks": {"capacity": True}}})
        self.assertEqual(report["alternatives"], {"a": [], "b": []})
        self.assertEqual(report["reasons"]["c"]["missing_checks"], ["permission"])
        self.assertEqual(report["reasons"]["c"]["missing_values"], ["minutes", "quality"])

    def test_reject_ambiguous_contracts(self):
        for r in (
            route(False, 4),
            route(1.0, 2),
            route(2, 4, 1),
            route(2, 2, "no"),
            {"values": {"spare": 1}},
            {"extra": {}},
            {"checks": {"unknown": False}},
        ):
            with self.assertRaises(ValueError):
                review({"a": r})
        with self.assertRaises(ValueError):
            review({"extra": route(1, 2)})
        for inventory, required, criteria in (
            ([], ["c"], {"t": "min"}),
            (["a", "a"], ["c"], {"t": "min"}),
            ("a", ["c"], {"t": "min"}),
            (["a"], [], {"t": "min"}),
            (["a"], ["c"], {}),
            (["a"], ["c"], {"t": "best"}),
        ):
            with self.assertRaises(ValueError):
                compare({}, inventory=inventory, required=required, criteria=criteria)

    def test_exclusive_time_against_occupied_minutes(self):
        count = 0
        for a, b, n, m, out, back in product(
            range(6), range(6), (1, 2), (1, 2), range(3), range(3)
        ):
            busy = set(range(a - out, a + n + back))
            duty = set(range(b, b + m))
            self.assertEqual(
                preserves_time([a, a + n], [b, b + m], outbound=out, inbound=back),
                busy.isdisjoint(duty),
            )
            count += 1
        self.assertEqual(count, 1296)
        self.assertIsNone(preserves_time((1, 2), (2, 4), outbound=0, inbound=None))
        self.assertIsNone(preserves_time((1, 2), (0, 1), outbound=None, inbound=2))
        self.assertFalse(preserves_time((1, 2), (1, 4), outbound=None, inbound=None))
        self.assertTrue(preserves_time((1, 2), (2, 4), outbound=None, inbound=0))
        self.assertIsNone(preserves_time(None, (1, 2), outbound=0, inbound=0))
        for visit, leg in [((2, 2), 1), ((1, 2), -1), ((0, True), 0)]:
            with self.assertRaises(ValueError):
                preserves_time(visit, (1, 2), outbound=leg, inbound=0)

    def test_collision_and_unresolved_originals(self):
        originals = {
            "a": {"name": "K", "year": 2, "ink": "blue"},
            "b": {"name": "K", "year": 2, "ink": "red"},
            "c": {},
        }
        result = equivalence(
            originals,
            inventory=list("abcd"),
            visible={"name": "K"},
            operations=["year", "ink", "weight"],
        )
        self.assertEqual(result["uncertain"], ["c"])
        self.assertEqual(result["missing"], ["d"])
        self.assertEqual(result["operations"]["ink"]["witness"], ["a", "b"])
        self.assertIs(result["operations"]["ink"]["sufficient"], False)
        self.assertIsNone(result["operations"]["year"]["sufficient"])
        self.assertEqual(result["operations"]["weight"]["missing_values"], ["a", "b"])
        self.assertIsNone(
            equivalence(
                {"a": {"name": "L"}}, inventory=["a"], visible={"name": "K"}, operations=["ink"]
            )["operations"]["ink"]["sufficient"]
        )
        with self.assertRaises(ValueError):
            equivalence({}, inventory=["x"], visible={}, operations=["name"])


# Each menu gives two triples of duty start, visit start and one-way minutes.
MENUS = [
    ((500, 480, 25), (540, 540, 20)),
    ((450, 480, 50), (590, 600, 10)),
    ((490, 480, 60), (660, 660, 30)),
    ((530, 540, 60), (630, 600, 10)),
    ((540, 540, 50), (675, 660, 25)),
    ((570, 600, 55), (690, 660, 15)),
    ((450, 480, 55), (585, 540, 25)),
    ((495, 480, 55), (610, 600, 10)),
    ((500, 480, 30), (660, 660, 25)),
    ((495, 540, 45), (630, 600, 35)),
    ((545, 540, 35), (670, 660, 20)),
    ((555, 600, 55), (710, 660, 35)),
    ((480, 480, 40), (555, 540, 35)),
    ((525, 480, 40), (585, 600, 15)),
    ((485, 480, 20), (660, 660, 15)),
    ((570, 540, 60), (635, 600, 15)),
]

TABLES = [
    (("word", "year", "seal"), ("HOME", "1912", "blue"), ("PORT", "1913", "red"), (0, 1)),
    (("title", "author", "page"), ("Rain", "Ford", "six"), ("Snow", "Lee", "nine"), (1, 2)),
    (("code", "shape", "color"), ("R", "circle", "yellow"), ("S", "square", "green"), (0, 2)),
    (("name", "city", "month"), ("Lily", "Paris", "May"), ("Iris", "Rome", "June"), (0, 1)),
    (("route", "gate", "day"), ("West", "four", "Friday"), ("East", "one", "Monday"), (1, 2)),
    (("mark", "size", "material"), ("moon", "small", "wood"), ("sun", "large", "iron"), (0, 2)),
]

FORMATS = [
    ("TIFF", "PNG", "PDF"),
    ("SVG", "PDF", "JPG"),
    ("PNG", "BMP", "TIFF"),
    ("PDF", "JPG", "PNG"),
    ("BMP", "TIFF", "SVG"),
    ("JPG", "SVG", "BMP"),
    ("EPS", "PNG", "JPG"),
    ("GIF", "EPS", "SVG"),
]


class Fixtures(unittest.TestCase):
    def test_visits(self):
        kept = 0
        for menu in MENUS:
            for i, j in product(range(2), repeat=2):
                home, (_, start, leg) = menu[i][0], menu[j]
                free = preserves_time(
                    (start, start + 30), (home, home + 10), outbound=leg, inbound=leg
                )
                self.assertEqual(free, i != j)
                kept += free
        self.assertEqual(kept, 32)

    def test_substitution(self):
        kept = 0
        for number, menu in enumerate(MENUS, 1):
            for h, start, leg in menu:
                for available in (True, False):
                    routes = {}
                    for name, travel in (("office", leg), ("home", 0)):
                        free = preserves_time(
                            (start, start + 30), (h, h + 10), outbound=travel, inbound=travel
                        )
                        routes[name] = {
                            "checks": {"duty": free, "slot": name == "office" or available},
                            "values": {"travel": travel},
                        }
                    report = compare(
                        routes,
                        inventory=["home", "office"],
                        required=["duty", "slot"],
                        criteria={"travel": "min"},
                    )
                    witness = available and number in (2, 4, 6, 7, 10, 12, 14, 16)
                    self.assertEqual(report["frontier"], ["home"] if witness else [])
                    kept += witness
        self.assertEqual(kept, 16)

    def test_operation_specific_equivalence(self):
        for fields, base, different, (i, j) in TABLES:
            for left, right in [(True, False), (False, True), (True, True), (False, False)]:
                rows = [different] * 3
                rows[i] = base
                rows[j] = (
                    base[0],
                    base[1] if left else different[1],
                    base[2] if right else different[2],
                )
                originals = {str(k): dict(zip(fields, row)) for k, row in enumerate(rows)}
                result = equivalence(
                    originals,
                    inventory=["0", "1", "2"],
                    visible={fields[0]: base[0]},
                    operations=fields[1:],
                )
                self.assertEqual(result["matches"], [str(i), str(j)])
                for op, answer in zip(fields[1:], (left, right)):
                    self.assertEqual(result["operations"][op]["sufficient"], answer)

    def test_unlisted_arrangements(self):
        for shared, other_output, other_input in FORMATS:
            for expected in ("AX", "AY", "BX", "BY"):
                outputs = {k: shared if k == expected[0] else other_output for k in "AB"}
                inputs = {k: shared if k == expected[1] else other_input for k in "XY"}
                evidence = {
                    a + b: {"checks": {"format": outputs[a] == inputs[b]}, "values": {"stages": 2}}
                    for a, b in product(outputs, inputs)
                }
                contract = {
                    "inventory": ["AX", "AY", "BX", "BY"],
                    "required": ["format"],
                    "criteria": {"stages": "min"},
                }
                self.assertEqual(compare(evidence, **contract)["frontier"], [expected])
                del evidence[expected]
                shortened = compare(evidence, **contract)
                self.assertEqual(shortened["unresolved"], [expected])
                self.assertIsNone(shortened["frontier"])


if __name__ == "__main__":
    unittest.main()
