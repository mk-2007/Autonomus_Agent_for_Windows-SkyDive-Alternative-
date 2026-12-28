"""Targeted UI Automation for supported controls in one Windows window."""

import json
import subprocess
from pathlib import Path

from .desktop import powershell

SCRIPT = Path(__file__).resolve().parents[1] / "src/windows/window-controls.ps1"
NATIVE = SCRIPT.parents[2] / "native/target/release/windows-agent-native.exe"


def _request(operation, **arguments):
    payload = json.dumps({"operation": operation, **arguments}).encode()
    if (operation in {"snapshot", "controls"} and arguments["window"]["app"] == "paint"
            and NATIVE.is_file()):
        result = subprocess.run([str(NATIVE)], input=payload, capture_output=True, timeout=25)
        if result.returncode:
            raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
        return json.loads(result.stdout)
    output = powershell(["-ExecutionPolicy", "RemoteSigned", "-File", SCRIPT],
                        payload=payload, timeout=25)
    return json.loads(output)


def list_windows():
    return _request("list")


def controls(window):
    return _request("controls", window=window)


def snapshot(window):
    """Read available controls and the supported app-specific state in one request."""
    return _request("snapshot", window=window)


def activate(window):
    """Bring the selected window forward and verify its foreground handle."""
    return _request("activate", window=window)


def invoke(window, control):
    return _request("invoke", window=window, control=control)
