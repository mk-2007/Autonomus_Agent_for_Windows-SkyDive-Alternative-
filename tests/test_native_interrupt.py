import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from assistant.escape import _native_listener
from assistant.turn import Turn, TurnCancelled
from assistant.voice import capture


class NativeInterruptTests(unittest.TestCase):
    def helper(self, script):
        spawn = subprocess.Popen
        children = []

        def launch(argv, **kwargs):
            self.assertEqual(argv[1:], ["watch-esc"])
            child = spawn([sys.executable, "-u", "-c", script], **kwargs)
            children.append(child)
            return child

        self.addCleanup(lambda: self.assertTrue(all(p.poll() is not None for p in children)))
        return patch("assistant.escape.subprocess.Popen", side_effect=launch)

    def test_esc_cancels_once(self):
        stop = threading.Event()
        callback = Mock(side_effect=stop.set)
        with self.helper("import sys; sys.stdout.buffer.write(b'READY\\nESC\\n')"):
            with _native_listener(callback, Mock()):
                self.assertTrue(stop.wait(2))
        callback.assert_called_once()

    def test_broken_startup_never_dispatches(self):
        with self.helper("pass"), self.assertRaisesRegex(RuntimeError, "arm"):
            with _native_listener(Mock(), Mock()):
                self.fail("Dispatched a task without a ready listener")

    def test_key_already_held_cancels_before_dispatch(self):
        turn = Turn(report=Mock())
        with self.helper("import sys; sys.stdout.buffer.write(b'ESC\\n')"):
            with _native_listener(turn.cancel, Mock()), self.assertRaises(TurnCancelled):
                turn.check()

    def test_disconnect_stops_turn(self):
        stop = threading.Event()
        report = Mock()
        with self.helper("import sys; sys.stdout.buffer.write(b'READY\\n')"):
            with _native_listener(stop.set, report):
                self.assertTrue(stop.wait(2))
        report.assert_called_once()

    def test_completed_turn_reaps_listener_without_cancelling(self):
        callback = Mock()
        with self.helper("import sys; sys.stdout.buffer.write(b'READY\\n'); sys.stdin.read()"):
            with _native_listener(callback, Mock()):
                pass
        callback.assert_not_called()

    def test_managed_capture_delegates_esc_to_turn(self):
        turn = Turn(report=Mock())
        pressed = Mock(return_value=False)
        with self.assertRaises(TurnCancelled):
            capture(pressed=pressed, stream=Mock(), pause=lambda _: turn.cancel(), report=Mock(), turn=turn)
        self.assertTrue(all(call.args == (0x77,) for call in pressed.call_args_list))
