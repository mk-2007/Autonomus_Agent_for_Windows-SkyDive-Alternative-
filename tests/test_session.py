import threading
import unittest
from unittest.mock import Mock, patch

from assistant.session import run_session
from assistant.voice import voice_turn


class SessionTests(unittest.TestCase):
    def test_stop_while_reviewing_discards_run_and_waits_for_key_release(self):
        held, visible = threading.Event(), threading.Event()
        messages, applied = [], []

        def report(message):
            messages.append(message)
            if "Press Enter to leave" in message:
                visible.set()
            if "Release Esc" in message:
                held.clear()

        def ask(prompt):
            if "replacement" in prompt:
                return "new task"
            held.set()
            self.assertTrue(visible.wait(2))
            return "r"

        def voice(**params):
            voice_turn(record=lambda: b"recording", recognize=lambda *args: "old task", **params)

        run_session(voice=voice, stopped=held.is_set, ask=ask, report=report,
                    desktop=lambda command, **kwargs: applied.append(command))
        self.assertTrue(any("Release Esc" in message for message in messages))
        self.assertEqual(applied, ["new task"])

    def test_redirect_before_slow_planner_returns(self):
        started, release, returned = (threading.Event() for _ in range(3))
        turns, applied = [], []

        def slow(*args):
            started.set()
            release.wait(3)
            returned.set()
            return "old result"

        def desktop(command, *, turn, plan, report):
            turns.append(turn.id)
            if command == "old":
                plan(command)
            applied.append(command)

        def redirect(prompt):
            started.clear()
            self.assertFalse(returned.is_set())
            return "corrected"

        try:
            with patch("assistant.session.generate", slow):
                run_session("old", desktop=desktop, ask=redirect, stopped=started.is_set, report=Mock())
        finally:
            release.set()
        self.assertTrue(returned.wait(1))
        self.assertEqual(applied, ["corrected"])
        self.assertEqual(len(set(turns)), 2)

    def test_cancel_transcription_then_dictate_correction(self):
        started, release = threading.Event(), threading.Event()
        transcripts, applied = [], []

        def recognize(audio, env):
            started.set()
            release.wait(3)
            return "stale"

        def voice(**params):
            if transcripts:
                params["execute"]("fresh")
            else:
                transcripts.append("requested")
                voice_turn(record=lambda: b"audio", recognize=recognize, **params)

        def redirect(prompt):
            self.assertIn("replacement", prompt)
            started.clear()
            return "/voice"

        try:
            run_session(voice=voice, stopped=started.is_set, ask=redirect, report=Mock(),
                        desktop=lambda command, **kwargs: applied.append(command))
        finally:
            release.set()
        self.assertEqual(applied, ["fresh"])
