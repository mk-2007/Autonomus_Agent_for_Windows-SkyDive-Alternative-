import base64
import json
import os
import unittest
from unittest.mock import Mock, patch

from assistant.desktop import powershell
from assistant.turn import Turn
from assistant.voice import voice_turn
from assistant.window_controls import build_steps, run_window_task
from assistant.window_native import list_windows
from assistant.window_session import run_window_session


PENCIL = {"name": "Pencil", "id": "PencilTool", "rect": [10, 10, 30, 30]}
ERASER = {"name": "Eraser", "id": "EraserTool", "rect": [40, 10, 30, 30]}


class WorkflowTests(unittest.TestCase):
    def test_voice_goal_discloses_planner_before_call_and_controls_stay_local(self):
        answers = iter(["1", "/controls", "/voice", ""])
        messages = []
        def voice(**kwargs):
            return kwargs["execute"]("goal: choose the drawing tool")
        def planner(payload, instruction):
            self.assertTrue(any("Planning with ollama" in m for m in messages))
            self.assertEqual(json.loads(payload), {"goal": "choose the drawing tool", "app": "paint",
                             "controls": [{"id": "PencilTool", "name": "Pencil"}]})
            return "fixture", '{"steps":[{"action":"invoke","id":"PencilTool"}]}'
        window = {"app": "paint", "title": "private document"}
        with patch.dict(os.environ, {"PROVIDER": "ollama"}), patch("assistant.session.generate", side_effect=planner) as plan, \
                patch("assistant.window_native.controls", return_value=[PENCIL]), \
                patch("assistant.window_controls.highlight"), patch("assistant.window_native.invoke", return_value="Selected Pencil"):
            run_window_session(ask=lambda _: next(answers), list_windows=lambda: [window], voice=voice,
                               report=messages.append, stopped=lambda: False)
        self.assertIn("Available controls: Pencil", messages)
        self.assertIn("Selected Pencil", messages)
        plan.assert_called_once()

    def test_entire_plan_rejected_before_first_action(self):
        for steps in [[], [{"id": "PencilTool", "action": "invoke"}, {"id": "other", "action": "invoke"}],
                      [{"id": "PencilTool", "action": "invoke"}] * 9,
                      [{"id": "PencilTool", "action": "draw"}]]:
            plan = Mock(return_value=("fixture", json.dumps({"steps": steps})))
            with self.subTest(steps=steps), patch("assistant.window_native.controls", return_value=[PENCIL]), \
                    patch("assistant.window_controls.highlight") as preview, self.assertRaises(ValueError):
                run_window_task("goal: draw", {"app": "paint"}, turn=Turn(report=Mock()), plan=plan)
            preview.assert_not_called()

    def test_hover_is_distinct_and_local(self):
        plan = Mock()
        steps = build_steps("hover over Pencil then select Eraser", "paint", [PENCIL, ERASER], plan)
        self.assertEqual(steps, [("hover", PENCIL), ("invoke", ERASER)])
        plan.assert_not_called()

    def test_missing_second_target_stops_with_first_effect(self):
        turn = Turn(report=Mock())
        with patch("assistant.window_native.controls", side_effect=[[PENCIL, ERASER], [PENCIL], []]), \
                patch("assistant.window_controls.highlight"), patch("assistant.window_native.invoke") as invoke, \
                self.assertRaisesRegex(ValueError, "no longer"):
            run_window_task("select Pencil then select Eraser", {"app": "paint"}, turn=turn, report=Mock())
        invoke.assert_called_once()
        self.assertEqual(turn.effects, ("Invoked Pencil",))

    def test_hover_rechecks_before_motion_and_never_invokes(self):
        for moved in (False, True):
            motion = Mock()
            def preview(*args, before_hover):
                before_hover()
                motion()
            fresh = dict(PENCIL, rect=[0, 0, 30, 30]) if moved else PENCIL
            with self.subTest(moved=moved), patch("assistant.window_native.controls",
                    side_effect=[[PENCIL], [fresh], [fresh]]), patch("assistant.window_controls.highlight", preview), \
                    patch("assistant.window_native.invoke") as invoke:
                def run():
                    return run_window_task("hover Pencil", {"app": "paint"}, turn=Turn(report=Mock()), report=Mock())
                if moved:
                    with self.assertRaises(ValueError):
                        run()
                    motion.assert_not_called()
                else:
                    self.assertEqual(run(), "Hovered over Pencil")
                    motion.assert_called_once()
                invoke.assert_not_called()

    @unittest.skipUnless(os.name == "nt" and os.getenv("TEST_APP_WORKFLOWS") == "1", "opt-in Windows apps")
    def test_speech_hover_and_goal_in_real_apps(self):
        audio = base64.b64decode(powershell(["-Command", """
            Start-Process mspaint.exe
            Start-Process 'ms-settings:system'
            Add-Type -AssemblyName System.Speech
            $v = New-Object System.Speech.Synthesis.SpeechSynthesizer
            $s = New-Object IO.MemoryStream
            $v.SetOutputToWaveStream($s)
            $v.Speak('Pencil')
            $v.Dispose()
            [Console]::Write([Convert]::ToBase64String($s.ToArray()))
        """]))
        choices = []
        # A narrow Settings window collapses its navigation pane. The fixture
        # exercises visible category controls in the expanded desktop layout.
        settings = next(w for w in list_windows() if w["app"] == "settings")
        window_pattern = f"""
            Add-Type -AssemblyName UIAutomationClient
            $w = [Windows.Automation.AutomationElement]::FromHandle([IntPtr]{int(settings["handle"])})
            if ($w.Current.ProcessId -ne {int(settings["pid"])}) {{ throw 'Settings window changed' }}
            $p = $w.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern)
        """
        prior = powershell(["-Command", window_pattern + "$p.Current.WindowVisualState.ToString()"]).strip()
        if prior == "Normal":
            self.addCleanup(powershell, ["-Command", window_pattern + "$p.SetWindowVisualState('Normal')"])
            powershell(["-Command", window_pattern + "$p.SetWindowVisualState('Maximized')"])
        def windows():
            choices[:] = list_windows()
            return choices
        apps = iter(["paint", "settings"])
        commands = iter(["/voice", "hover over Eraser then select Eraser", "/window",
                         "goal: visit Gaming then System", ""])
        def ask(prompt):
            if prompt.startswith("Select a window"):
                app = next(apps)
                return str(next(i for i, w in enumerate(choices, 1) if w["app"] == app))
            if prompt.startswith("[R]un"):
                return "r"
            self.assertTrue(prompt.startswith("Window command"), prompt)
            return next(commands)
        def voice(**kwargs):
            voice_turn(record=lambda: audio, env={"SPEECH_PROVIDER": "windows"}, **kwargs)
        def plan(task, instruction):
            data = json.loads(task)
            self.assertEqual(data["app"], "settings")
            self.assertEqual(data.keys(), {"app", "controls", "goal"})
            return "fixture", json.dumps({"steps": [{"action": "invoke", "id": i} for i in ("Gaming", "System")]})
        messages = []
        with patch("assistant.session.generate", plan):
            run_window_session(voice=voice, list_windows=windows, ask=ask, report=messages.append, stopped=lambda: False)
        for message in ("Selected in paint: Pencil", "Hovered over Eraser", "Selected in paint: Eraser",
                        "Selected in settings: Gaming", "Selected in settings: System"):
            self.assertIn(message, messages)
