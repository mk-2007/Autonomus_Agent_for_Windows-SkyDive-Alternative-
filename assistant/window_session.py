"""Select a local Windows app and share it across typed and spoken turns."""

import subprocess
import os

from .desktop import powershell
from .session import escape_down, run_session
from .voice import clean_task, voice_turn
from .window_controls import GOAL_PREFIX


def speak_verified(message):
    script = """
        $ErrorActionPreference = 'Stop'
        [Console]::InputEncoding = [Text.Encoding]::UTF8
        Add-Type -AssemblyName System.Speech
        $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
        try { $speaker.Speak([Console]::In.ReadToEnd()) } finally { $speaker.Dispose() }
    """
    powershell(["-Command", script], payload=message.encode("utf-8"), timeout=30)


def pick_window(windows, ask, report):
    if not windows:
        report("No supported windows found.")
        return None
    for index, window in enumerate(windows, 1):
        label = f"{window['app']} — {window['title']}"
        report(f"{index}. " + "".join(char if char.isprintable() else " " for char in label))
    while True:
        choice = ask("Select a window by number, or Enter to cancel: ").strip()
        if not choice:
            return None
        if choice.isascii() and choice.isdigit() and len(choice) <= 9 and 1 <= int(choice) <= len(windows):
            return windows[int(choice) - 1]
        report("Choose a number from the list.")


def run_window_session(*, ask=input, report=print, list_windows=None, execute=None, voice=voice_turn,
                       stopped=escape_down, speak=False, announce=speak_verified):
    if list_windows is None:
        from .window_native import list_windows
    if execute is None:
        from .window_controls import run_window_task as execute
    window = pick_window(list_windows(), ask, report)
    if window is None:
        return

    def dispatch(command, *, turn, plan, report):
        if command.casefold() in ("/controls", "list controls"):
            from .window_native import controls
            report("Available controls: " + (", ".join(c["name"] for c in controls(window)) or "(none)"))
            return
        options = {}
        if GOAL_PREFIX.match(command):
            provider = os.getenv("PROVIDER", "gemini")
            report(f"Planning with {provider}. Sending the goal, app ID and visible control names and IDs.")
            options["plan"] = plan
        result = execute(command, window, turn=turn, report=report, **options)
        if speak and turn.status == "Verified":
            turn.check()
            try:
                announce(result or "Window action verified.")
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                report(f"Verified action completed. Spoken feedback unavailable: {error}")

    while True:
        command = clean_task(ask("Window command, /controls, /voice, /window, or Enter to finish: "))
        if not command:
            return
        if command.casefold() == "/window":
            window = pick_window(list_windows(), ask, report) or window
            continue
        try:
            run_session(None if command.casefold() == "/voice" else command, ask=ask, report=report,
                        stopped=stopped, desktop=dispatch, voice=voice, redirect=False,
                        voice_destination="the local selected-window controller")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            report(f"Window task stopped: {error}")
