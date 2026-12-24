"""Tests for the advanced features. Run: python -m unittest tests.test_advanced_features
(or python tests/test_advanced_features.py). No Windows/Ollama needed."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wpa.features.code_debugger import debug_and_fix
from wpa.features.job_applications import CandidateProfile, build_fill_plan, match_field
from wpa.features.multi_agent import MultiAgentOrchestrator, plan_task, route_instruction
from wpa.features.ui_operator import UIAction, UIResult, operate_ui
from wpa.features.word_editor import append_to_word, read_word_document, replace_in_word


class WordTests(unittest.TestCase):
    def test_create_append_replace_with_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = str(Path(tmp) / "notes.docx")
            append_to_word(doc, "Hello Swapna", style="Heading 1")
            append_to_word(doc, "Draft version")
            result = replace_in_word(doc, "Draft", "Final")
            self.assertIn("Replaced 1", str(result))
            self.assertTrue(Path(result.backup_path).exists())
            text = read_word_document(doc)
            self.assertIn("Hello Swapna", text)
            self.assertIn("Final version", text)


class FakeBackend:
    def __init__(self):
        self.seen = []

    def perform(self, action):
        action.validate()
        self.seen.append(action)
        return UIResult(True, f"did {action.action}")


class UITests(unittest.TestCase):
    def test_click_action_validates_and_runs(self):
        backend = FakeBackend()
        result = operate_ui(
            UIAction("click", window_title="Notepad", control_text="Save"), backend
        )
        self.assertTrue(result.ok)

    def test_blocked_keys_and_blind_clicks_rejected(self):
        with self.assertRaises(ValueError):
            UIAction("press_keys", keys="%{F4}").validate()
        with self.assertRaises(ValueError):
            UIAction("click", window_title="Notepad").validate()  # no label


class JobTests(unittest.TestCase):
    def test_field_mapping_and_plan(self):
        self.assertEqual(match_field("Email Address"), "email")
        self.assertEqual(match_field("LinkedIn Profile"), "linkedin")
        self.assertIsNone(match_field("Favourite colour"))
        profile = CandidateProfile(
            values={"full_name": "Test User", "email": "t@example.com", "phone": "123"}
        )
        plan = build_fill_plan(["Full Name", "Email", "Notice Period", "Hobbies"], profile)
        self.assertEqual(plan["fill"]["Full Name"], "Test User")
        self.assertEqual(plan["missing_profile_values"], ["Notice Period"])
        self.assertEqual(plan["unknown_fields"], ["Hobbies"])


class CodeDebuggerTests(unittest.TestCase):
    def _project(self, tmp: str) -> Path:
        project = Path(tmp)
        (project / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        (project / "check.py").write_text(
            "from calc import add\nassert add(2, 3) == 5, 'add is broken'\nprint('ok')\n"
        )
        return project

    def test_fixes_and_reruns(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(tmp)
            fixer = lambda error, sources: {
                "calc.py": "def add(a, b):\n    return a + b\n"
            }
            result = debug_and_fix(
                str(project), f"{sys.executable} check.py", fixer=fixer
            )
            self.assertTrue(result.fixed, str(result))
            self.assertIn("a + b", (project / "calc.py").read_text())

    def test_restores_originals_when_fix_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._project(tmp)
            fixer = lambda error, sources: {"calc.py": "def add(a, b):\n    return 0\n"}
            result = debug_and_fix(
                str(project), f"{sys.executable} check.py",
                max_attempts=2, fixer=fixer,
            )
            self.assertFalse(result.fixed)
            self.assertTrue(result.restored)
            self.assertIn("a - b", (project / "calc.py").read_text())


class MultiAgentTests(unittest.TestCase):
    def test_routing_and_planning(self):
        self.assertEqual(route_instruction("edit my Word document"), "document")
        self.assertEqual(route_instruction("apply for this job"), "job")
        self.assertEqual(route_instruction("fix the failing test"), "coder")
        plan = plan_task("open notepad and then click the Save button")
        self.assertGreaterEqual(len(plan.steps), 2)

    def test_orchestrator_shares_results(self):
        classify = lambda instruction, board: ("echo", {"text": instruction})
        execute = lambda name, args: (True, f"ran: {args['text']}")
        plan = MultiAgentOrchestrator(classify, execute).run(
            "edit the Word document and then fix the code"
        )
        self.assertTrue(all(step.success for step in plan.steps))


if __name__ == "__main__":
    unittest.main(verbosity=2)
