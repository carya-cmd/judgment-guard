from itertools import product
import unittest
from judgment_guard.examples import contrast


class Examples(unittest.TestCase):
    def test_unknown(self):
        self.assertEqual(contrast({"A": True}, {})["unjudged"], ["A"])
        for p, j in (
            ({}, {}),
            ({"a": 1}, {}),
            ({"a": True}, {"b": False}),
            ({"a": False}, {"a": None}),
        ):
            with self.assertRaises(ValueError):
                contrast(p, j)

    def test_workshop(self):
        old = {"A": True, "B": True, "C": False, "D": False}
        x = contrast(old, {"A": False, "B": True, "C": True})
        self.assertEqual(x["restore"], ["C"])
        self.assertEqual(x["remove"], ["A"])
        self.assertEqual(x["collisions"], [dict(old=True, include="B", exclude="A")])
        self.assertEqual(x["unjudged"], ["D"])

    def test_all_expressions(self):
        ids = "ABCD"
        for a in product((False, True), repeat=4):
            proxy = dict(zip(ids, a))
            for obs in product((False, True, None), repeat=4):

                def fits(pred):
                    return all(v is None or z == v for z, v in zip(pred, obs))

                examples = {k: v for k, v in zip(ids, obs) if v is not None}
                r = contrast(proxy, examples)
                narrowing = any(
                    fits([x and y for x, y in zip(a, b)])
                    for b in product((False, True), repeat=4)
                )
                remap = any(
                    fits([table[x] for x in a]) for table in product((False, True), repeat=2)
                )
                self.assertEqual(narrowing, r["narrowing_possible"])
                self.assertEqual(remap, r["old_label_sufficient_for_examples"])
