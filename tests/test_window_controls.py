import unittest
from unittest.mock import Mock, patch

from assistant.turn import Turn, TurnCancelled
from assistant.window_controls import resolve, run_window_task


SEVEN = {"id": "num7Button", "name": "Seven", "rect": [-300, 10, 40, 30]}
FILE = {"id": "File", "name": "File", "rect": [50, 10, 40, 30]}


class WindowControlTests(unittest.TestCase):
    def test_resolves_visible_control_only(self):
        for command, expected in [("press seven", SEVEN), ("Click the 7 button.", SEVEN),
                                  ("open file menu", FILE), ("File", FILE)]:
            self.assertEqual(resolve(command, [FILE, SEVEN]), expected)
        for command in ("open file then press seven", "press eight", "open file and exit"):
            with self.assertRaises(ValueError):
                resolve(command, [FILE, SEVEN])
        with self.assertRaises(ValueError):
            resolve("press seven", [SEVEN, SEVEN])

    def test_reobserve_before_invoking(self):
        window = {"hwnd": 12}
        with patch("assistant.window_native.controls", side_effect=[[FILE], [FILE]]) as controls, \
             patch("assistant.window_controls.highlight") as preview, \
             patch("assistant.window_native.invoke", return_value="File menu expanded") as invoke:
            turn = Turn(report=Mock())
            self.assertEqual(run_window_task("open file menu", window, turn=turn, report=Mock()), "File menu expanded")
            preview.assert_called_once_with(window, FILE["rect"], turn)
            self.assertEqual(controls.call_count, 2)
            invoke.assert_called_once_with(window, FILE)
            self.assertEqual(turn.status, "Verified")

    def test_changed_target_or_cancel_never_invokes(self):
        for cancel in [False, True]:
            turn = Turn(report=Mock())
            moved = {**FILE, "rect": [100, 10, 40, 30]}
            with patch("assistant.window_native.controls", side_effect=[[FILE], [moved]]), \
                 patch("assistant.window_controls.highlight", side_effect=lambda *_: turn.cancel() if cancel else None), \
                 patch("assistant.window_native.invoke") as invoke:
                with self.assertRaises(TurnCancelled if cancel else ValueError):
                    run_window_task("File", {}, turn=turn, report=Mock())
                invoke.assert_not_called()
