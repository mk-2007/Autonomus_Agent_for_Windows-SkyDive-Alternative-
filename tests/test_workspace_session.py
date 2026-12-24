import os
import unittest
from unittest.mock import Mock, patch

from assistant.voice import voice_turn
from assistant.workspace_session import run_workspace_session


WINDOWS = [
    {"app": "paint", "title": "Private painting", "handle": 1, "pid": 11},
    {"app": "paint", "title": "Second painting", "handle": 2, "pid": 12},
    {"app": "settings", "title": "Settings", "handle": 3, "pid": 13},
]


class WorkspaceSessionTests(unittest.TestCase):
    def test_reviewed_speech_and_followup_use_only_selected_windows(self):
        answers = iter(["1,1", "3,0", "3,2", "/voice", "e", "corrected goal", "r", "another goal", ""])
        messages, calls = [], []
        announce = Mock()

        def voice(**kwargs):
            voice_turn(record=lambda: b"audio", recognize=lambda *args: "misheard goal",
                       env={"SPEECH_PROVIDER": "windows"}, **kwargs)

        def execute(goal, windows, *, turn, plan, report):
            self.assertTrue(any(m.startswith("Planning with ollama") for m in messages))
            calls.append((goal, [w["handle"] for w in windows], turn.id))
            turn.state("Verified")
            return "Verified result"

        with patch.dict(os.environ, {"PROVIDER": "ollama"}):
            run_workspace_session(ask=lambda _: next(answers), report=messages.append, list_windows=lambda: WINDOWS,
                                  execute=execute, voice=voice, speak=True, announce=announce, stopped=lambda: False)
        self.assertEqual([c[:2] for c in calls], [("corrected goal", [3, 2]), ("another goal", [3, 2])])
        self.assertNotEqual(calls[0][2], calls[1][2])
        self.assertEqual(announce.call_count, 2)
        self.assertTrue(any("Reviewed text goes to the ollama workspace planner" in m for m in messages))

    def test_reselect_replaces_scope_and_failure_does_not_speak(self):
        answers = iter(["1,2", "/windows", "1,3", "try", ""])
        execute = Mock(side_effect=ValueError("Window unavailable"))
        messages = []
        announce = Mock()
        run_workspace_session(ask=lambda _: next(answers), report=messages.append, list_windows=lambda: WINDOWS,
                              execute=execute, speak=True, announce=announce, stopped=lambda: False)
        self.assertEqual(execute.call_args.args, ("try", [WINDOWS[0], WINDOWS[2]]))
        self.assertIn("Workspace goal stopped: Window unavailable", messages)
        announce.assert_not_called()

    def test_cancelling_voice_review_never_dispatches(self):
        answers = iter(["1,2", "/voice", "", ""])
        execute = Mock()
        def voice(**kwargs):
            voice_turn(record=lambda: b"audio", recognize=lambda *args: "unreviewed goal", **kwargs)
        run_workspace_session(ask=lambda _: next(answers), report=Mock(), list_windows=lambda: WINDOWS,
                              execute=execute, voice=voice, stopped=lambda: False)
        execute.assert_not_called()
