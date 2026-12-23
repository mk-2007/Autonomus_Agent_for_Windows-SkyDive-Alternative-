import base64
import os
import json
import time
import unittest
from unittest.mock import Mock

from assistant.desktop import launch, powershell, save_note
from assistant.voice import voice_turn
from assistant.window_native import controls, list_windows
from assistant.window_session import run_window_session


class WindowSessionTests(unittest.TestCase):
    def test_selection_and_feedback(self):
        windows = [{"app": "calculator", "title": "Calculator"}, {"app": "notepad", "title": "Test"}]
        answers = iter(["9", "1", "press five", "/window", "2", "open file menu", ""])
        applied = []
        announce = Mock()

        def execute(command, window, *, turn, report):
            applied.append((window, command))
            turn.state("Verified")
            return "verified"

        run_window_session(ask=lambda _: next(answers), list_windows=lambda: windows,
                           execute=execute, report=Mock(), stopped=lambda: False, speak=True, announce=announce)
        self.assertEqual(applied, [(windows[0], "press five"), (windows[1], "open file menu")])
        self.assertEqual(announce.call_count, 2)

    @unittest.skipUnless(os.name == "nt" and os.getenv("TEST_WINDOW_CONTROLS") == "1", "opt-in Windows controls")
    def test_voice_and_keyboard_across_two_real_windows(self):
        existing = {w["handle"] for w in list_windows() if w["app"] == "calculator"}
        launch("calculator")
        note = save_note("")
        powershell(["-Command", """$path = [Console]::In.ReadToEnd() | ConvertFrom-Json
            Start-Process (Join-Path $env:SystemRoot 'System32/notepad.exe') -ArgumentList ('"' + $path + '"')
        """], payload=json.dumps(str(note)).encode())
        audio = base64.b64decode(powershell(["-Command", """
            $ErrorActionPreference = 'Stop'
            Add-Type -AssemblyName System.Speech
            $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
            $wav = New-Object IO.MemoryStream
            $voice.SetOutputToWaveStream($wav)
            $voice.Speak('Seven')
            $voice.Dispose()
            [Console]::Write([Convert]::ToBase64String($wav.ToArray()))
        """]))
        apps = iter(["calculator", "notepad"])
        commands = iter(["/voice", "/window", "open file menu", ""])
        choices = []
        messages = []

        def enumerate_windows():
            for _ in range(4):
                choices[:] = [w for w in list_windows() if
                              (w["app"] == "calculator" and w["handle"] not in existing)
                              or (w["app"] == "notepad" and note.stem in w["title"])]
                if {"calculator", "notepad"} <= {w["app"] for w in choices}:
                    break
                time.sleep(0.3)
            return choices

        def ask(prompt):
            if prompt.startswith("Select a window"):
                app = next(apps)
                return str(next(i for i, w in enumerate(choices, 1) if w["app"] == app))
            if prompt.startswith("[R]un"):
                return "r"
            self.assertTrue(prompt.startswith("Window command"), prompt)
            return next(commands)

        def speak_command(**kwargs):
            voice_turn(record=lambda: audio, env={"SPEECH_PROVIDER": "windows"}, **kwargs)

        run_window_session(ask=ask, report=messages.append, list_windows=enumerate_windows,
                           voice=speak_command, stopped=lambda: False)
        self.assertTrue(any(m.startswith("Calculator display:") and m.endswith("7") for m in messages), messages)
        self.assertIn("Expanded menu: File", messages)
        selected = next(w for w in choices if w["app"] == "notepad")
        with self.assertRaisesRegex(RuntimeError, "selected window changed"):
            controls({**selected, "pid": -1})
