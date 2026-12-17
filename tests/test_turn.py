import json
import unittest
from contextlib import chdir
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import Mock

from assistant.desktop import run_desktop, write_in_notepad
from assistant.turn import Turn, TurnCancelled


class TurnTests(unittest.TestCase):
    def test_stop_while_planning_discards_response(self):
        start = Mock()
        turn = Turn(report=Mock())

        def plan(*args):
            turn.cancel()
            return "fixture", '{"apps":["calculator"]}'

        with self.assertRaises(TurnCancelled):
            run_desktop("open", turn=turn, plan=plan, inspect=list, start=start)
        start.assert_not_called()
        self.assertEqual(turn.effects, ())

    def test_cancel_during_launch_then_redirect(self):
        entered, finish = Event(), Event()
        turn = Turn(report=Mock())
        running = []

        def start(app):
            entered.set()
            if not finish.wait(3):
                raise TimeoutError("test action did not resume")
            running.append(app)

        def first_turn():
            try:
                run_desktop("open both", turn=turn, inspect=lambda: running[:], start=start,
                            plan=lambda *_: ("fixture", '{"apps":["notepad","calculator"]}'), report=Mock())
            except TurnCancelled:
                pass

        worker = Thread(target=first_turn)
        worker.start()
        try:
            self.assertTrue(entered.wait(3))
            turn.cancel()
        finally:
            finish.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(running, ["notepad"])
        self.assertEqual(turn.effects, ("Requested launch of notepad",))
        plan = Mock(return_value=("fixture", '{"apps":["notepad"]}'))
        replacement = Turn(report=Mock())
        self.assertNotEqual(turn.id, replacement.id)
        run_desktop("open notepad", turn=replacement, inspect=lambda: running[:], plan=plan, report=Mock())
        self.assertEqual(json.loads(plan.call_args.args[0])["running"], ["notepad"])
        self.assertEqual(replacement.status, "Verified")

    def test_stop_after_disk_write_records_actual_contents(self):
        turn = Turn(report=Mock())

        def edit(path, content):
            path.write_text(content, encoding="utf-8")
            turn.cancel()

        with TemporaryDirectory() as tmp, chdir(tmp), self.assertRaises(TurnCancelled):
            write_in_notepad("note", edit=edit, turn=turn)
        self.assertIn("matches requested content", turn.effects[-1])
