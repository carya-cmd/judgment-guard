import unittest

from judgment_guard.disclosure import screen


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.people = list("ABCD")
        self.questions = ["color", "morning"]
        self.facts = {p: {"color": p in "AB", "morning": p in "AC"} for p in self.people}

    def test_each_answer_can_isolate_the_anonymous_person(self):
        r = screen(self.people, self.questions, facts=self.facts, complete=True)
        for q in self.questions:
            self.assertEqual(r["separate"][q]["sizes"], [2, 2, 2, 2])
        self.assertEqual(r["combined"]["sizes"], [1, 1, 1, 1])
        self.assertEqual(r["status"], "reduced")
        self.assertEqual(r["keep"], ["color"])
        self.assertEqual(r["hold"], ["morning"])
        self.assertEqual(r["planned"]["sizes"], [2, 2, 2, 2])

    def test_order_before_observation(self):
        r = screen(self.people, self.questions[::-1], facts=self.facts, complete=True)
        self.assertEqual(r["keep"], ["morning"])
        self.assertEqual(r["hold"], ["color"])

    def test_compatible(self):
        for p in self.people:
            self.facts[p]["morning"] = p not in "AB"
        r = screen(self.people, self.questions, facts=self.facts, complete=True)
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["planned"]["sizes"], [2, 2, 2, 2])
        self.assertEqual(r["keep"], self.questions)
        self.assertEqual(
            screen(self.people, self.questions, facts=self.facts, complete=True, minimum=3)[
                "status"
            ],
            "withhold",
        )

    def test_no_branch_matters(self):
        facts = {p: {"color": p != "D"} for p in self.people}
        r = screen(self.people, ["color"], facts=facts, complete=True)
        self.assertEqual(r["combined"]["sizes"], [3, 3, 3, 1])
        self.assertEqual(r["keep"], [])
        self.assertEqual(r["status"], "withhold")

    def test_history_cannot_be_suppressed(self):
        r = screen(self.people, ["morning"], facts=self.facts, complete=True, history=["color"])
        self.assertEqual(r["status"], "withhold")
        self.assertEqual(r["planned"]["sizes"], [2, 2, 2, 2])
        r = screen(self.people, [], facts=self.facts, complete=True, history=self.questions)
        self.assertEqual(r["status"], "prior_shortfall")
        self.assertIsNone(r["planned"])
        r = screen(["A"], [], facts={"A": {}}, complete=True)
        self.assertEqual(r["status"], "prior_shortfall")

    def test_maximum_is_not_greedy(self):
        # First question conflicts with both others. B and C have the same split.
        facts = {p: {"A": p in "AB", "B": p in "AC", "C": p in "BD"} for p in self.people}
        r = screen(self.people, list("ABC"), facts=facts, complete=True)
        self.assertEqual(r["keep"], ["B", "C"])
        self.assertEqual(r["hold"], ["A"])
        self.assertEqual(r["status"], "reduced")

    def test_incomplete(self):
        for complete, facts in [
            (False, self.facts),
            (True, {}),
            (True, {**self.facts, "A": {}}),
            (True, {**self.facts, "A": {"color": True, "morning": None}}),
        ]:
            r = screen(self.people, self.questions, facts=facts, complete=complete)
            self.assertEqual(r["status"], "unresolved")
            self.assertEqual(r["hold"], self.questions)
            self.assertEqual(r["keep"], [])
            self.assertIsNone(r["planned"])

    def test_malformed(self):
        invalid = [
            {"candidates": ["A", "A"]},
            {"questions": ["morning", "morning"]},
            {"history": ["color"]},
            {"minimum": True},
            {"minimum": 1},
            {"questions": [str(i) for i in range(11)]},
            {"complete": 1},
            {"facts": {"A": {"color": 1}}},
            {"facts": {"E": {}}},
            {"facts": {"A": {"unknown": True}}},
        ]
        for change in invalid:
            arguments = {
                "candidates": self.people,
                "questions": self.questions,
                "facts": self.facts,
                "complete": True,
            }
            with self.subTest(change=change), self.assertRaises(ValueError):
                screen(**{**arguments, **change})


if __name__ == "__main__":
    unittest.main()
