"""Run discrete, observable actions against one reserved Notepad document."""

import json
from pathlib import Path
import subprocess

from .turn import TurnCancelled


def staged_edit(path, text, turn, *, powershell):
    script = Path(__file__).resolve().parents[1] / "src/windows/edit-notepad.ps1"

    def run(stage):
        payload = json.dumps({"path": str(path), "text": text, "stage": stage})
        return powershell(["-ExecutionPolicy", "RemoteSigned", "-File", script],
                          payload=payload.encode(), timeout=30)

    try:
        turn.action("Opened note in Notepad", run, "open")
        turn.action("Entered and checked text in Notepad", run, "edit")
        turn.action("Invoked Notepad Save", run, "save")
    except TurnCancelled:
        try:
            observation = run("observe").strip()
        except (RuntimeError, OSError, subprocess.SubprocessError):
            observation = "could not observe the target editor"
        turn.note(f"Notepad editor: {observation}")
        raise
