"""Run with python3 -m unittest discover -s scripts/support -p test_community.py."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("community", Path(__file__).with_name("abora-community.py"))
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class CommunityTests(unittest.TestCase):
    def test_state(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, XDG_STATE_HOME=directory):
            self.assertEqual(app.read_state("learn-nix"), {})
            app.write_state("learn-nix", completed=[0])
            app.write_state("learn-nix", lesson=2)
            self.assertEqual(app.read_state("learn-nix"), {"completed": [0], "lesson": 2})
            path = app.state_path("learn-nix")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for invalid in ("[]", "null", "broken"):
                path.write_text(invalid)
                self.assertEqual(app.read_state("learn-nix"), {})

    def test_progress(self):
        self.assertEqual(app.completed_lessons({"completed": [0, 0, 1, -1, 999, True, "2"]}), {0, 1})
        self.assertEqual(app.completed_lessons({"completed": None}), set())
        for _, _, _, choices, answer, _ in app.LESSONS:
            self.assertIn(answer, range(len(choices)))

    def test_resume(self):
        self.assertEqual(app.resume_lesson({}), 0)
        self.assertEqual(app.resume_lesson({"completed": [0, 1]}), 2)
        self.assertEqual(app.resume_lesson({"completed": [0, 2]}), 1)
        self.assertEqual(app.resume_lesson({"completed": list(range(len(app.LESSONS)))}), len(app.LESSONS) - 1)


if __name__ == "__main__":
    unittest.main()
