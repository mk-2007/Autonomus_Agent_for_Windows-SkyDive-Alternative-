import json
import unittest
from unittest.mock import Mock, patch

from assistant.cross_app import check_evidence, run_cross_goal
from assistant.turn import Turn, TurnCancelled


WINDOWS = [{"handle": 1, "app": "paint", "title": "private"},
           {"handle": 2, "app": "calculator", "title": "private"}]


class CrossAppTests(unittest.TestCase):
    def snapshot(self, window):
        if window["app"] == "calculator":
            return {"state": {"display": self.display}, "controls": []}
        return {"state": {"selected_tool": self.tool}, "controls": [
            {"id": key, "name": key, "rect": [0, 0, 10, 10]} for key in ("PencilTool", "EraserTool")]}

    def setUp(self):
        self.display = "0"
        self.tool = "EraserTool"
        self.turn = Turn(report=Mock())

    def test_focus_change_invalidates_a_decision_and_selects_different_target(self):
        observed = []
        def planner(payload, instructions):
            data = json.loads(payload)
            self.assertNotIn("private", payload)
            self.assertNotIn("rect", payload)
            display = data["windows"][1]["state"]["display"]
            observed.append(display)
            if data["history"]:
                decision = {"action": "done", "evidence": [{"window": "w1", "key": "selected_tool", "value": self.tool}]}
            else:
                decision = {"action": "invoke", "window": "w1", "id": "PencilTool" if display == "0" else "EraserTool"}
            return "fixture", json.dumps(decision)

        def apply(task, window, *, turn, plan, report):
            _, raw = plan(json.dumps({"controls": [{"id": "EraserTool", "name": "EraserTool"}]}), "")
            self.assertEqual(json.loads(raw)["steps"][0]["id"], "EraserTool")
            return "Verified Eraser"

        with patch("assistant.window_native.snapshot", self.snapshot), \
                patch("assistant.window_native.activate", side_effect=lambda w: setattr(self, "display", "7")), \
                patch("assistant.cross_app.run_window_task", side_effect=apply) as dispatch:
            run_cross_goal("Choose tool from display", WINDOWS, turn=self.turn, plan=planner, report=Mock())
        self.assertEqual(observed, ["0", "7", "7"])
        dispatch.assert_called_once()

    def test_invalid_decision_and_false_completion_have_no_effect(self):
        for decision in [{"action": "done", "evidence": []}, {"action": "invoke", "window": "w3", "id": "PencilTool"},
                         {"action": "done", "evidence": [{"window": "w2", "key": "display", "value": "7"}]}]:
            with self.subTest(decision=decision), patch("assistant.window_native.snapshot", self.snapshot), \
                    patch("assistant.window_native.activate") as activate, self.assertRaises(ValueError):
                run_cross_goal("task", WINDOWS, turn=self.turn, plan=lambda *_: ("fixture", json.dumps(decision)))
            activate.assert_not_called()

    def test_cancel_during_inference_discards_result(self):
        def cancel(*_):
            self.turn.cancel()
            return "fixture", '{"action":"invoke","window":"w1","id":"PencilTool"}'
        with patch("assistant.window_native.snapshot", self.snapshot), patch("assistant.window_native.activate") as activate, \
                self.assertRaises(TurnCancelled):
            run_cross_goal("task", WINDOWS, turn=self.turn, plan=cancel)
        activate.assert_not_called()

    def test_history_evidence_must_reference_a_verified_action(self):
        with self.assertRaises(ValueError):
            check_evidence([{"step": True}], [], [{}])
        with self.assertRaises(ValueError):
            check_evidence([{"step": 2}], [], [{}])
