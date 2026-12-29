"""Run on an interactive Windows desktop: python -m benchmarks.escape_latency."""

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from statistics import median
import subprocess
from threading import Event, Thread
from time import perf_counter_ns, sleep
from unittest.mock import patch

from assistant import window_native
from assistant.session import escape_down, run_session
from assistant.turn import TurnCancelled


def new_paint_window():
    known = {w["handle"] for w in window_native.list_windows()}
    subprocess.Popen(["mspaint.exe"])
    for _ in range(10):
        fresh = [w for w in window_native.list_windows()
                 if w["app"] == "paint" and w["handle"] not in known]
        if len(fresh) == 1:
            return fresh[0]
        if len(fresh) > 1:
            raise RuntimeError("More than one new Paint window appeared.")
        sleep(0.2)
    raise RuntimeError("Paint did not open a fresh window.")


def trial(scenario, window, backend, index):
    # Background test runners may lack foreground rights. Claim the fixture
    # window with a zero-distance pointer event before adapter verification.
    user32 = ctypes.windll.user32
    user32.mouse_event(1, 0, 0, 0, 0)
    user32.SetForegroundWindow(wintypes.HWND(window["handle"]))
    window_native.activate(window)
    state = window_native.snapshot(window)
    target_id = "EraserTool" if state["state"]["selected_tool"] == "PencilTool" else "PencilTool"
    target = next(c for c in state["controls"] if c["id"] == target_id)
    foreground = ctypes.windll.user32.GetForegroundWindow
    foreground.restype = wintypes.HWND
    started = Event()
    release_model = Event()
    timestamps = {}
    errors = []

    class CancelMarker:
        # Turn.cancel sets registered waiters under its lock.
        def set(self):
            timestamps["cancel"] = perf_counter_ns()

    def inject():
        if not started.wait(6):
            errors.append("Scenario did not start.")
            return
        # Vary the injection phase relative to the polling baseline's 20 ms tick.
        sleep((40 + (index * 7) % 20) / 1000)
        if foreground() != window["handle"]:
            errors.append("Paint lost focus before Esc injection.")
            return
        if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            errors.append("Esc was already held down.")
            return
        timestamps["esc"] = perf_counter_ns()
        ctypes.windll.user32.keybd_event(0x1B, 0, 0, 0)
        try:
            # Give the 20 ms polling baseline a full opportunity to see the key.
            sleep(0.05)
        finally:
            ctypes.windll.user32.keybd_event(0x1B, 0, 2, 0)

    def model(*args):
        timestamps["start"] = perf_counter_ns()
        started.set()
        if not release_model.wait(6):
            raise RuntimeError("Cancellation did not abandon the slow model.")
        return "fixture", "finished"

    def invoke():
        timestamps["start"] = perf_counter_ns()
        started.set()
        window_native.invoke(window, target)
        timestamps["action_finish"] = perf_counter_ns()

    def desktop(task, *, turn, plan, report):
        with turn.wake_on_cancel(CancelMarker()):
            try:
                if scenario == "slow_model":
                    plan("fixture", "fixture")
                else:
                    turn.action("Select Paint tool", invoke)
                turn.action("Unexpected subsequent action", lambda: errors.append("Next action ran."))
            except TurnCancelled:
                timestamps["stopped"] = perf_counter_ns()
                expected = () if scenario == "slow_model" else ("Select Paint tool",)
                if turn.effects != expected:
                    errors.append(f"Unexpected recorded effects: {turn.effects}")
                raise

    sender = Thread(target=inject)
    sender.start()
    try:
        with patch("assistant.session.generate", model):
            options = {"stopped": escape_down} if backend == "poll" else {}
            run_session("benchmark", desktop=desktop, report=lambda _: None, redirect=False, **options)
        timestamps["returned"] = perf_counter_ns()
    finally:
        release_model.set()
        sender.join()
    if errors:
        raise RuntimeError(" ".join(errors))
    order = ["start", "esc", "cancel"]
    if scenario == "paint_action":
        order.append("action_finish")
        if window_native.snapshot(window)["state"]["selected_tool"] != target_id:
            raise RuntimeError("Paint did not apply the admitted action.")
    order.extend(["stopped", "returned"])
    if any(k not in timestamps for k in order) or any(
        timestamps[a] > timestamps[b] for a, b in zip(order, order[1:])
    ):
        raise RuntimeError(f"Trial did not interrupt the requested operation: {timestamps}")
    return {k + "_ms": round((timestamps[k] - timestamps["esc"]) / 1e6, 3)
            for k in order[2:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--backend", choices=["native", "poll"], default="native")
    args = parser.parse_args()
    if os.name != "nt" or not window_native.NATIVE.is_file() or args.samples < 1:
        parser.error("Use Windows with a release native helper and at least one sample.")
    window = new_paint_window()
    try:
        for scenario in ("slow_model", "paint_action"):
            samples = [trial(scenario, window, args.backend, i) for i in range(args.samples)]
            print(json.dumps({"scenario": scenario, "backend": args.backend, "samples": samples,
                              "median": {k: median(s[k] for s in samples) for k in samples[0]}}),
                  flush=True)
    finally:
        # Close only the new window, after rechecking its identity.
        if window in window_native.list_windows():
            ctypes.windll.user32.PostMessageW(wintypes.HWND(window["handle"]), 0x0010, 0, 0)


if __name__ == "__main__":
    main()
