"""Unattended Windows acceptance test for the Notepad edit/save boundary."""

import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from assistant import desktop
from assistant.turn import Turn, TurnCancelled


@unittest.skipUnless(os.name == "nt" and os.getenv("TEST_LIVE_NOTEPAD") == "1", "opt-in Windows GUI")
class NotepadInterruptionTests(unittest.TestCase):
    def test_stop_after_real_edit_and_verify_corrected_document(self):
        original = Turn(report=lambda _: None)
        effects = []
        dispatch = desktop.powershell

        def stop_after_edit(args, **options):
            result = dispatch(args, **options)
            payload = options.get("payload")
            if payload:
                operation = json.loads(payload)
                if "stage" in operation:
                    effects.append((operation["stage"], Path(operation["path"])))
                    if operation["stage"] == "edit":
                        original.cancel()
            return result

        def plan(request, instructions):
            return "fixture", json.dumps({"action": "create_note", "text": json.loads(request)["task"]})

        with patch.object(desktop, "powershell", stop_after_edit), self.assertRaises(TurnCancelled):
            desktop.run_desktop("First draft", turn=original, plan=plan, report=lambda _: None)

        stages = [stage for stage, _ in effects]
        self.assertIn("edit", stages)
        self.assertNotIn("save", stages)
        first_file = next(path for stage, path in effects if stage == "edit")
        self.assertEqual(first_file.read_bytes(), b"")
        self.assertIn("Notepad editor: matches proposal", original.effects)
        self.assertIn(f"File on disk does not match requested content: {first_file}", original.effects)

        corrected = Turn(report=lambda _: None)
        messages = []
        desktop.run_desktop("Corrected draft", turn=corrected, plan=plan, report=messages.append)
        saved, = [Path(message.removeprefix("Verified saved note: ")) for message in messages
                  if message.startswith("Verified saved note: ")]
        self.assertNotEqual(saved, first_file)
        self.assertEqual(saved.read_text(encoding="utf-8"), "Corrected draft")
        self.assertEqual(first_file.read_bytes(), b"")
