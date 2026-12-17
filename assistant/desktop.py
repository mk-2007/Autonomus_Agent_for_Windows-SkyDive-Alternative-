import json
import os
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4

from .provider import generate
from .turn import Turn, TurnCancelled

PROGRAMS = {"calculator": "calc.exe", "notepad": "notepad.exe"}
INSTRUCTIONS = (
    'Given a JSON object with task and running app IDs, return exactly one JSON object. '
    'For a new text document in Notepad return {"action":"create_note","text":"full requested content"}. '
    'The app chooses a fresh filename in notes/ and verifies the saved document. '
    'For launch-only tasks return {"apps":["calculator","notepad"]} with only requested IDs in order. '
    'Return {"apps":[]} for unsupported tasks, including edits to existing files, specific paths or mixed workflows.'
)


def note_text(plan):
    if plan == {"action": "unsupported"}:
        raise ValueError("This version supports writing a plain-text note.")
    if not isinstance(plan, dict) or plan.keys() != {"action", "text"} or plan["action"] != "create_note":
        raise ValueError("Invalid note proposal.")
    text = plan["text"]
    if (not isinstance(text, str) or not text.strip()
            or re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]",
                         text.replace("\r\n", "\n"))
            or len(text.encode("utf-16-le")) > 32000):
        raise ValueError("Invalid note content.")
    return text


def save_note(text):
    directory = Path.cwd() / "notes"
    path = directory / f"{uuid4()}.txt"
    return _create_file(path, text)


def _create_file(path, text):
    path.parent.mkdir(exist_ok=True)
    with path.open("xb") as handle:
        handle.write(text.encode("utf-8"))
    return path


def powershell(args, *, payload=None, timeout=10):
    if os.name != "nt":
        raise RuntimeError("Desktop actions require Windows.")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([shell, "-NoProfile", "-NonInteractive", *args],
                            input=payload, capture_output=True, timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip() or "Windows adapter failed.")
    return result.stdout.decode(errors="replace")


def observe():
    names = powershell(["-Command", "Get-Process -Name CalculatorApp,Calculator,Win32Calc,Notepad "
                        "-ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq "
                        "(Get-Process -Id $PID).SessionId } | ForEach-Object { $_.ProcessName }; exit 0"])
    names = set(names.lower().split())
    running = []
    if names.intersection({"calculatorapp", "calculator", "win32calc"}):
        running.append("calculator")
    if "notepad" in names:
        running.append("notepad")
    return running


def launch(app):
    executable = PROGRAMS[app]
    powershell(["-Command", "Start-Process -ErrorAction Stop -FilePath "
                f"(Join-Path $env:SystemRoot 'System32/{executable}')"])


def edit_notepad(path, text):
    script = Path(__file__).resolve().parents[1] / "src/windows/edit-notepad.ps1"
    powershell(["-ExecutionPolicy", "RemoteSigned", "-File", script],
               payload=json.dumps({"path": str(path), "text": text}, ensure_ascii=False).encode(), timeout=30)


def write_in_notepad(text, *, edit=edit_notepad, pause=time.sleep, turn=None):
    path = Path.cwd() / "notes" / f"{uuid4()}.txt"
    try:
        if turn is None:
            _create_file(path, "")
            edit(path, text)
        else:
            turn.action(f"Reserved file: {path}", _create_file, path, "")
            if edit is edit_notepad:
                from .notepad_stages import staged_edit
                staged_edit(path, text, turn, powershell=powershell)
            else:
                turn.action(f"Edited document: {path}", edit, path, text)
        for attempt in range(20):
            if turn is not None:
                turn.check()
            saved = path.read_bytes().decode("utf-8")
            if saved.replace("\r\n", "\n") == text.replace("\r\n", "\n"):
                return path
            pause(0.1)
        raise ValueError("The saved file did not match the proposed text.")
    except TurnCancelled:
        if path.exists():
            try:
                matches = path.read_bytes().decode("utf-8").replace("\r\n", "\n") == text.replace("\r\n", "\n")
                detail = "matches requested content" if matches else "does not match requested content"
            except (OSError, UnicodeError):
                detail = "could not be read"
            turn.note(f"File on disk {detail}: {path}")
        raise
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"Notepad workflow stopped. Inspect {path}\n{error}") from error


def run_desktop(task, *, inspect=observe, start=launch, plan=generate, pause=time.sleep,
                report=print, write=write_in_notepad, turn=None):
    active = turn if turn is not None else Turn(report=lambda _: None)
    active.state("Planning")
    running = inspect()
    active.check()
    provider, raw = plan(json.dumps({"task": task, "running": running}), INSTRUCTIONS)
    active.check()
    proposal = json.loads(raw)
    if isinstance(proposal, dict) and proposal.get("action") == "create_note":
        text = note_text(proposal)
        report(f"Plan ({provider}): create a new document in Notepad and verify its contents.")
        active.state("Acting")
        if turn is not None and write is write_in_notepad:
            path = write(text, turn=turn)
        else:
            path = active.action("Created Notepad document", write, text)
        active.state("Verified")
        report(f"Verified saved note: {path}")
        return
    if not isinstance(proposal, dict) or proposal.keys() != {"apps"}:
        raise ValueError("Invalid desktop plan.")
    apps = proposal["apps"]
    if (not isinstance(apps, list) or any(not isinstance(app, str) or app not in PROGRAMS for app in apps)
            or len(set(apps)) != len(apps)):
        raise ValueError("Invalid desktop plan.")
    if not apps:
        raise ValueError("Desktop mode supports opening Calculator and Notepad or creating a new Notepad document.")
    report(f"Plan ({provider}): ensure running: {', '.join(apps)}")
    active.state("Acting")
    for app in apps:
        if app in inspect():
            continue
        active.action(f"Requested launch of {app}", start, app)
        for attempt in range(10):
            pause(0.3)
            active.check()
            if app in inspect():
                break
        else:
            raise RuntimeError(f"Could not verify {app} started. Stopped.")
        report(f"Observed {app} running.")
    if not set(apps).issubset(inspect()):
        raise RuntimeError("Requested apps are no longer all running.")
    active.state("Verified")
    report(f"Verified running: {', '.join(apps)}")
