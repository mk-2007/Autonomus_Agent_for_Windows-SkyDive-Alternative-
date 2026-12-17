import json
from pathlib import Path
import unittest

from assistant.notepad_stages import staged_edit
from assistant.turn import Turn, TurnCancelled


class NotepadStageTests(unittest.TestCase):
    def test_cancel_after_each_native_operation(self):
        for interrupted, stages in [
            ("open", ["open", "observe"]),
            ("edit", ["open", "edit", "observe"]),
            ("save", ["open", "edit", "save", "observe"]),
        ]:
            with self.subTest(interrupted=interrupted):
                turn = Turn(report=lambda line: None)
                called = []

                def shell(args, *, payload, timeout):
                    stage = json.loads(payload)["stage"]
                    called.append(stage)
                    if stage == interrupted:
                        turn.cancel()
                    return "empty" if interrupted == "open" else "matches proposal"

                with self.assertRaises(TurnCancelled):
                    staged_edit(Path("target.txt"), "note", turn, powershell=shell)
                self.assertEqual(called, stages)
                self.assertTrue(turn.effects[-1].startswith("Notepad editor: "))

    def test_observation_failure_preserves_cancelled_outcome(self):
        turn = Turn(report=lambda line: None)
        turn.cancel()

        def shell(args, *, payload, timeout):
            self.assertEqual(json.loads(payload)["stage"], "observe")
            raise RuntimeError("window gone")

        with self.assertRaises(TurnCancelled):
            staged_edit(Path("target.txt"), "note", turn, powershell=shell)
        self.assertIn("could not observe", turn.effects[-1])
