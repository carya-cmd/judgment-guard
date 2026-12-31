import tempfile
import time
import unittest
from pathlib import Path

from judgment_guard.offers_demo import HELPER, prepare, respond


class OneCheck(unittest.TestCase):
    """After one check, the page may ask only whether that match still stands."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "gallery.sqlite"
        self.g = prepare(self.path)
        self.shift = 0
        self.g.clock = lambda: time.time() + self.shift

    def toggle(self, task, field):
        version = self.g.current(task)["version"]
        answer = respond(
            self.g, {"op": "toggle", "task": task, "version": version, "field": field}
        )
        self.assertFalse(answer["held"])

    def still(self, task, ticket):
        answer = respond(self.g, {"op": "still", "task": task, "ticket": ticket})
        self.assertEqual(set(answer), {"view", "current"})
        return answer["current"]

    def test_a_match_ends_with_its_terms_and_does_not_come_back(self):
        ticket = respond(self.g, {"op": "check", "task": "proof"})["ticket"]
        before = self.path.read_bytes()
        self.assertTrue(self.still("proof", ticket))
        self.assertEqual(self.path.read_bytes(), before)
        self.toggle("proof", "disclose")
        self.assertFalse(self.still("proof", ticket))
        self.toggle("proof", "disclose")
        self.assertFalse(self.still("proof", ticket))
        self.assertTrue(respond(self.g, {"op": "check", "task": "proof"})["ticket"])

    def test_a_match_ends_after_five_minutes(self):
        ticket = respond(self.g, {"op": "check", "task": "proof"})["ticket"]
        self.shift = 290
        self.assertTrue(self.still("proof", ticket))
        self.shift = 302
        self.assertFalse(self.still("proof", ticket))
        self.assertEqual(self.g.offer("proof", HELPER, ticket)["status"], "held")
        for bad in (
            {"op": "still", "task": "proof"},
            {"op": "still", "task": "proof", "ticket": None},
        ):
            with self.assertRaises(ValueError):
                respond(self.g, bad)


if __name__ == "__main__":
    unittest.main()
