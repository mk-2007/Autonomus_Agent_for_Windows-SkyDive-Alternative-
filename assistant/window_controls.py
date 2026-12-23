"""Resolve one requested control against the selected window's current UI."""

import ctypes
from ctypes import wintypes
import math
import json
import re
import time

from .provider import generate


def highlight(window, rect, turn, *, before_hover=None):
    """Draw four nonactivating, click-through border windows in physical pixels."""
    x, y, w, h = map(round, rect)
    if w < 3 or h < 3:
        raise ValueError("The selected control is too small to preview.")
    ui = ctypes.WinDLL("user32", use_last_error=True)
    create = ui.CreateWindowExW
    create.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                       wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    create.restype = wintypes.HWND
    ui.DestroyWindow.argtypes = [wintypes.HWND]
    ui.UpdateWindow.argtypes = [wintypes.HWND]
    ui.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    ui.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = ui.SetThreadDpiAwarenessContext(-4)  # Per-monitor DPI aware v2
    if not previous:
        raise ctypes.WinError(ctypes.get_last_error())
    handles = []
    raised = False
    hwnd = window["handle"]
    try:
        ui.WindowFromPoint.argtypes = [wintypes.POINT]
        ui.WindowFromPoint.restype = wintypes.HWND
        ui.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        ui.GetAncestor.restype = wintypes.HWND
        ui.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]
        center = wintypes.POINT(x + w // 2, y + h // 2)
        def exposed():
            hit = ui.WindowFromPoint(center)
            return hit and ui.GetAncestor(hit, 2) == hwnd
        if not exposed():
            turn.check()
            ui.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            already_topmost = bool(ui.GetWindowLongW(hwnd, -20) & 8)
            if not ui.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x13):
                raise ctypes.WinError(ctypes.get_last_error())
            raised = not already_topmost
            for _ in range(20):
                if exposed():
                    break
                turn.check()
                time.sleep(0.05)
            else:
                raise ValueError("Bring the selected window into view and repeat the command.")
        if before_hover:
            before_hover()
            turn.check()
            if not exposed():
                raise ValueError("The selected control is covered.")
            if not ui.SetPhysicalCursorPos(center.x, center.y):
                raise ctypes.WinError(ctypes.get_last_error())
            actual = wintypes.POINT()
            if (not ui.GetPhysicalCursorPos(ctypes.byref(actual)) or (actual.x, actual.y) != (center.x, center.y)
                    or not exposed()):
                raise RuntimeError("The pointer did not reach the selected control.")
        # STATIC / SS_BLACKRECT, with a contrasting WS_BORDER and no focus.
        for left, top, width, height in [(x, y, w, 4), (x, y+h-4, w, 4),
                                        (x, y, 4, h), (x+w-4, y, 4, h)]:
            turn.check()
            border = create(0x080000a8, "STATIC", "", 0x90800004, left, top, width, height,
                          None, None, None, None)
            if not border:
                raise ctypes.WinError(ctypes.get_last_error())
            handles.append(border)
            ui.UpdateWindow(border)
        for _ in range(16):
            turn.check()
            time.sleep(0.05)
        if before_hover:
            actual = wintypes.POINT()
            # A tooltip may now be the topmost surface at the cursor.
            if not ui.GetPhysicalCursorPos(ctypes.byref(actual)) or (actual.x, actual.y) != (center.x, center.y):
                raise RuntimeError("The pointer moved during the hover.")
    finally:
        for hwnd in handles:
            ui.DestroyWindow(hwnd)
        if raised:
            ui.SetWindowPos(window["handle"], -2, 0, 0, 0, 0, 0x13)
        ui.SetThreadDpiAwarenessContext(previous)


NUMBERS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def resolve(task, controls):
    words = " ".join(task.casefold().strip(" .!?").split())
    match = re.fullmatch(r"(?:please )?(?:(?:click(?: on)?|press|open|select|invoke) )?(?:the )?(.+)", words)
    if not match:
        raise ValueError("Specify one visible control.")
    target = re.sub(r" (?:button|menu)$", "", match[1])
    names = {target}
    if target in NUMBERS or target in set("0123456789"):
        digit = NUMBERS.index(target) if target in NUMBERS else int(target)
        names.update((str(digit), NUMBERS[digit], f"num{digit}button"))
    matches = [item for item in controls if names.intersection((item["id"].casefold(), item["name"].casefold()))]
    if len(matches) != 1:
        available = ", ".join(str(item["name"]) for item in controls)
        raise ValueError(f"Specify one unambiguous control. Available: {available or '(none)'}")
    return matches[0]


GOAL_PREFIX = re.compile(r"^/?goal(?:\s*:\s*|\s+)", re.I)
LIMIT = 8


def build_steps(task, app, controls, plan):
    goal = GOAL_PREFIX.match(task)
    if goal:
        request = {"goal": task[goal.end():], "app": app,
                   "controls": [{"id": c["id"], "name": c["name"]} for c in controls]}
        if not request["goal"].strip():
            raise ValueError("Describe the goal after 'goal'.")
        _, raw = plan(json.dumps(request), 'Return only {"steps":[{"action":"invoke","id":"visible ID"}]}. '
                      'Use invoke or hover, maximum 8 steps. Use only listed controls. Return {"steps":[]} '
                      'if any part cannot be completed. Selecting a tool does not draw on the canvas.')
        proposal = json.loads(raw)
        if not isinstance(proposal, dict) or proposal.keys() != {"steps"}:
            raise ValueError("Invalid window plan.")
        steps = proposal["steps"]
    else:
        steps = []
        for phrase in re.split(r"\s+(?:and\s+then|then)\s+", task, flags=re.I):
            hover = re.match(r"^(?:please\s+)?hover(?:\s+over|\s+on)?\s+", phrase, re.I)
            target = resolve(phrase[hover.end():] if hover else phrase, controls)
            steps.append({"action": "hover" if hover else "invoke", "id": target["id"]})
    if not isinstance(steps, list) or not 1 <= len(steps) <= LIMIT:
        raise ValueError("The request must be achievable in one to eight visible control actions.")
    validated = []
    for step in steps:
        if (not isinstance(step, dict) or step.keys() != {"action", "id"}
                or step["action"] not in ("hover", "invoke")):
            raise ValueError("Invalid control action.")
        matches = [c for c in controls if c["id"] == step["id"]]
        if len(matches) != 1:
            raise ValueError("Plan refers to an unavailable or ambiguous control.")
        validated.append((step["action"], matches[0]))
    return validated


def run_window_task(task, window, *, turn, report=print, plan=generate):
    from . import window_native

    turn.state("Planning")
    initial = window_native.controls(window)
    steps = build_steps(task, window.get("app", ""), initial, plan)
    turn.check()
    report("Steps: " + " then ".join(f"{op} {c['name']}" for op, c in steps))
    for index, (op, expected) in enumerate(steps):
        turn.check()
        visible = initial if index == 0 and not GOAL_PREFIX.match(task) else window_native.controls(window)
        matches = [c for c in visible if c["id"] == expected["id"] and c["name"] == expected["name"]]
        if len(matches) != 1:
            raise ValueError("The planned control is no longer available.")
        selected = matches[0]
        rect = selected["rect"]
        if len(rect) != 4 or not all(math.isfinite(v) for v in rect) or min(rect[2:]) < 3:
            raise ValueError("The selected control has no usable screen bounds.")
        turn.state("Previewing")
        report("Target: " + selected["name"])
        def revalidate():
            current = [c for c in window_native.controls(window) if c["id"] == selected["id"]]
            if current != [selected]:
                raise ValueError("The selected control changed during preview. Try the request again.")

        if op == "hover":
            turn.action("Hovered over " + selected["name"],
                        lambda: highlight(window, rect, turn, before_hover=revalidate))
        else:
            highlight(window, rect, turn)
        turn.check()
        revalidate()
        if op == "invoke":
            turn.state("Acting")
            result = turn.action("Invoked " + selected["name"], window_native.invoke, window, selected)
        else:
            result = "Hovered over " + selected["name"]
        report(result)
    turn.state("Verified")
    return result
