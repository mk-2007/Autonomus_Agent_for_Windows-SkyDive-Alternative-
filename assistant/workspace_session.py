"""Interactive goals across an explicit set of local windows."""

import os
import subprocess

from .session import escape_down, run_session
from .voice import clean_task, voice_turn
from .window_native import list_windows as native_list_windows
from .window_session import speak_verified


def pick_windows(windows, ask, report):
    from .cross_app import MAX_WINDOWS
    if len(windows) < 2:
        report("Open at least two supported windows, then start workspace mode again.")
        return []
    for index, window in enumerate(windows, 1):
        label = f"{window['app']} — {window['title']}"
        report(f"{index}. " + "".join(ch if ch.isprintable() else " " for ch in label))
    while True:
        reply = ask("Select workspace windows by number (e.g. 1,2), or Enter to cancel: ").strip()
        if not reply:
            return []
        tokens = [part.strip() for part in reply.split(",")]
        if all(part.isascii() and part.isdigit() and len(part) <= 9 for part in tokens):
            indices = [int(part) for part in tokens]
            if (2 <= len(indices) <= MAX_WINDOWS and len(set(indices)) == len(indices)
                    and all(1 <= i <= len(windows) for i in indices)):
                return [windows[i - 1] for i in indices]
        report(f"Choose two to {MAX_WINDOWS} different numbers from the list, separated by commas.")


def run_workspace_session(*, ask=input, report=print, list_windows=None, execute=None, voice=voice_turn,
                          stopped=escape_down, speak=False, announce=speak_verified):
    list_windows = list_windows or native_list_windows
    if execute is None:
        from .cross_app import run_cross_goal as execute
    windows = pick_windows(list_windows(), ask, report)
    if not windows:
        return
    provider = os.getenv("PROVIDER", "gemini")

    def dispatch(goal, *, turn, plan, report):
        report(f"Planning with {provider}. Each step sends the goal, selected app IDs, "
               "supported control names and IDs, observed state and action history.")
        result = execute(goal, windows, turn=turn, plan=plan, report=report)
        if speak and turn.status == "Verified":
            turn.check()
            try:
                announce(result or "Workspace goal verified.")
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                report(f"Goal completed. Spoken feedback unavailable: {error}")

    while True:
        # Aliases follow the user's selection order, including same-app windows.
        report("Workspace: " + ", ".join(f"w{i} {window['app']}" for i, window in enumerate(windows, 1)))
        goal = clean_task(ask("Workspace goal, /voice, /windows, or Enter to finish: "))
        if not goal:
            return
        if goal.casefold() == "/windows":
            windows = pick_windows(list_windows(), ask, report) or windows
            continue
        try:
            run_session(None if goal.casefold() == "/voice" else goal, ask=ask, report=report,
                        stopped=stopped, desktop=dispatch, voice=voice, redirect=False,
                        voice_destination=f"the {provider} workspace planner")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            report(f"Workspace goal stopped: {error}")
