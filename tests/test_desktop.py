import json
import unittest
from contextlib import chdir
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from assistant.desktop import note_text, run_desktop, write_in_notepad


def planner(proposal):
    return Mock(return_value=("fixture", json.dumps(proposal)))


class DesktopTests(unittest.TestCase):
    def test_repeat_goal_and_verify(self):
        running = set()
        start = Mock(side_effect=running.add)
        for _ in range(2):
            run_desktop("open both", plan=planner({"apps": ["calculator", "notepad"]}),
                        start=start, inspect=lambda: list(running), report=Mock(), pause=Mock())
        self.assertEqual([call.args[0] for call in start.call_args_list], ["calculator", "notepad"])

    def test_slow_start_then_partial_failure(self):
        start = Mock()
        states = [[], [], [], ["notepad"], ["notepad"]] + [["notepad"]] * 10
        with self.assertRaisesRegex(RuntimeError, "verify calculator"):
            run_desktop("open both", plan=planner({"apps": ["notepad", "calculator"]}),
                        start=start, inspect=Mock(side_effect=states), report=Mock(), pause=Mock())
        self.assertEqual(start.call_count, 2)

    def test_failed_first_launch_stops_second(self):
        start = Mock()
        with self.assertRaisesRegex(RuntimeError, "verify notepad"):
            run_desktop("open both", plan=planner({"apps": ["notepad", "calculator"]}),
                        start=start, inspect=list, report=Mock(), pause=Mock())
        start.assert_called_once_with("notepad")

    def test_invalid_plans(self):
        for proposal in [{"apps": []}, {"apps": ["notepad", "notepad"]}, {"apps": ["cmd.exe"]},
                         {"action": "create_note", "text": "ok", "path": "other.txt"}]:
            write, start = Mock(), Mock()
            with self.subTest(proposal=proposal), self.assertRaises(ValueError):
                run_desktop("task", plan=planner(proposal), inspect=list, write=write, start=start)
            start.assert_not_called()
            write.assert_not_called()
        for text in ["", "  ", "bad\x1b[2J", "\ud800", "x" * 16001]:
            with self.assertRaises(ValueError):
                note_text({"action": "create_note", "text": text})
        with self.assertRaises(ValueError):
            note_text({"action": "unsupported"})

    def test_editor_failure_does_not_report_success(self):
        report = Mock()
        with self.assertRaisesRegex(RuntimeError, "editor"):
            run_desktop("write", plan=planner({"action": "create_note", "text": "draft"}), inspect=list,
                        write=Mock(side_effect=RuntimeError("editor unavailable")), report=report)
        self.assertFalse(any("Verified" in call.args[0] for call in report.call_args_list))

    def test_disk_verification(self):
        text = "Café ☕\nTrain ticket"
        with TemporaryDirectory() as tmp, chdir(tmp):
            def edit(path, content):
                self.assertEqual(path.read_bytes(), b"")
                path.write_bytes(content.replace("\n", "\r\n").encode())

            self.assertEqual(write_in_notepad(text, edit=edit).read_text(encoding="utf-8"), text)
            with self.assertRaisesRegex(RuntimeError, "did not match"):
                write_in_notepad(text, edit=lambda p, s: p.write_bytes((s + " ").encode()), pause=Mock())
