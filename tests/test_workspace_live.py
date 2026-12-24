"""Unattended end-to-end workspace test with real Windows apps and local speech."""

import base64
import json
import os
import time
import unittest
from unittest.mock import patch

from assistant.desktop import powershell
from assistant.voice import voice_turn
from assistant import window_native


@unittest.skipUnless(os.name == "nt" and os.getenv("TEST_WORKSPACE_GOALS") == "1",
                     "opt-in Windows speech and two real windows")
class WorkspaceLiveTests(unittest.TestCase):
    def test_one_voice_goal_branches_on_observed_calculator_display(self):
        from assistant.workspace_session import run_workspace_session

        existing = {w["handle"] for w in window_native.list_windows()}
        speech = powershell(["-Command", """
            $ErrorActionPreference = 'Stop'
            Start-Process calc.exe
            Start-Process mspaint.exe
            Add-Type -AssemblyName System.Speech
            $v = New-Object System.Speech.Synthesis.SpeechSynthesizer
            $s = New-Object IO.MemoryStream
            $v.SetOutputToWaveStream($s)
            $v.Speak('Press seven in Calculator then select the pencil in Paint')
            $v.Dispose()
            [Console]::Write([Convert]::ToBase64String($s.ToArray()))
        """])
        selected = {}
        for _ in range(5):
            for w in window_native.list_windows():
                if w["handle"] not in existing and w["app"] in ("paint", "calculator"):
                    selected[w["app"]] = w
            if len(selected) == 2:
                break
            time.sleep(0.2)
        self.assertEqual(set(selected), {"paint", "calculator"})
        calc, paint = selected["calculator"], selected["paint"]
        answers = iter(["1,2", "/voice", "r", ""])
        observations = []
        def planner(payload, _instructions):
            data = json.loads(payload)
            self.assertIn("paint", data["goal"].lower())
            windows = {w["app"]: w for w in data["windows"]}
            c, p = windows["calculator"], windows["paint"]
            display = str(c["state"]["display"])
            pencil = p["state"]["selected_tool"] == "PencilTool"
            observations.append((display, pencil))
            if not display.rstrip().endswith("7"):
                step = {"action": "invoke", "window": c["alias"], "id": "num7Button"}
            elif not pencil:
                step = {"action": "invoke", "window": p["alias"], "id": "PencilTool"}
            else:
                step = {"action": "done", "evidence": [
                    {"window": c["alias"], "key": "display", "value": display},
                    {"window": p["alias"], "key": "selected_tool", "value": "PencilTool"}]}
            return "fixture", json.dumps(step)

        eraser = next(c for c in window_native.controls(paint) if c["id"] == "EraserTool")
        window_native.invoke(paint, eraser)
        messages = []
        def voice(**kwargs):
            voice_turn(record=lambda: base64.b64decode(speech), env={"SPEECH_PROVIDER": "windows"}, **kwargs)
        with patch("assistant.session.generate", planner):
            run_workspace_session(ask=lambda _: next(answers), report=messages.append,
                                  list_windows=lambda: [calc, paint], voice=voice, stopped=lambda: False)
        self.assertEqual(len(observations), 3, messages)
        self.assertFalse(observations[0][0].endswith("7"))
        self.assertEqual(observations[1:], [(observations[1][0], False), (observations[1][0], True)])
        self.assertTrue(window_native.snapshot(calc)["state"]["display"].rstrip().endswith("7"))
        self.assertEqual(window_native.snapshot(paint)["state"]["selected_tool"], "PencilTool")
