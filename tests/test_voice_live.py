"""Opt-in human microphone acceptance check using the real Windows recognizer and editor."""

import base64
import json
import os
from pathlib import Path
import unittest

from assistant.desktop import powershell, run_desktop
from assistant.voice import voice_turn
from assistant.speech import windows_transcript


@unittest.skipUnless(os.getenv("TEST_WINDOWS_SPEECH") == "1", "opt-in Windows speech and GUI")
class WindowsSpeechTest(unittest.TestCase):
    def test_recorded_command_to_verified_note(self):
        speech = powershell(["-Command", """
            $ErrorActionPreference = 'Stop'
            Add-Type -AssemblyName System.Speech
            $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
            $stream = New-Object IO.MemoryStream
            $synth.SetOutputToWaveStream($stream)
            $synth.Speak('Create a note in Notepad')
            $synth.Dispose()
            [Console]::Write([Convert]::ToBase64String($stream.ToArray()))
        """])
        saved = []

        def fixture_plan(task, instructions):
            transcript = json.loads(task)["task"]
            self.assertIn("notepad", transcript.casefold())
            return "fixture", json.dumps({"action": "create_note", "text": transcript})

        def verify(message):
            if message.startswith("Verified saved note: "):
                saved.append(Path(message.removeprefix("Verified saved note: ")))

        voice_turn(env={"SPEECH_PROVIDER": "windows"}, record=lambda: base64.b64decode(speech),
                   ask=lambda _: "r", report=lambda _: None,
                   execute=lambda task: run_desktop(task, plan=fixture_plan, report=verify))
        self.assertEqual(len(saved), 1)
        self.assertIn("notepad", saved[0].read_text(encoding="utf-8").casefold())


@unittest.skipUnless(os.getenv("TEST_LIVE_VOICE") == "1", "requires a person at the Windows microphone")
class LiveVoiceTest(unittest.TestCase):
    def test_spoken_notepad_request(self):
        print("Say 'Create a note in Notepad', then review the transcript. Enter R to run.", flush=True)
        saved = []
        recognized = []
        displayed = ""

        def recognize(audio, env):
            words = windows_transcript(audio)
            recognized.append(bool(words.strip()))
            return words

        def fixture_plan(task, instructions):
            words = json.loads(task)["task"].casefold()
            self.assertIn("notepad", words)
            return "test fixture", json.dumps({"action": "create_note", "text": "Voice acceptance test"})

        def verified(message):
            print(message, flush=True)
            if message.startswith("Verified saved note: "):
                saved.append(Path(message.removeprefix("Verified saved note: ")))

        def review(prompt):
            print(prompt, end="", flush=True)
            answer = input()
            if answer.strip().lower() == "r" and "notepad" not in displayed.casefold():
                print("The test planner needs the word Notepad. Type 'Create a note in Notepad' below, then R.")
                return "e"
            return answer

        def display(message):
            nonlocal displayed
            if message.startswith("Transcript: "):
                displayed = message
            print(message, flush=True)

        voice_turn(env={"SPEECH_PROVIDER": "windows", "PROVIDER": "fixture"}, recognize=recognize,
                   ask=review, report=display,
                   execute=lambda task: run_desktop(task, plan=fixture_plan, report=verified))
        self.assertEqual(len(saved), 1)
        self.assertEqual(recognized, [True])
        self.assertEqual(saved[0].read_text(encoding="utf-8"), "Voice acceptance test")
