"""Resolve one requested control against the selected window's current UI."""

import ctypes
from ctypes import wintypes
import math
import re
import time


def highlight(window, rect, turn):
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
        # STATIC / SS_BLACKRECT, with a contrasting WS_BORDER and no focus.
        for left, top, width, height in [(x, y, w, 4), (x, y+h-4, w, 4),
                                        (x, y, 4, h), (x+w-4, y, 4, h)]:
            turn.check()
            hwnd = create(0x080000a8, "STATIC", "", 0x90800004, left, top, width, height,
                          None, None, None, None)
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            handles.append(hwnd)
            ui.UpdateWindow(hwnd)
        for _ in range(16):
            turn.check()
            time.sleep(0.05)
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


def run_window_task(task, window, *, turn, report=print):
    from . import window_native

    turn.state("Planning")
    selected = resolve(task, window_native.controls(window))
    rect = selected["rect"]
    if len(rect) != 4 or not all(math.isfinite(v) for v in rect) or min(rect[2:]) < 3:
        raise ValueError("The selected control has no usable screen bounds.")
    turn.state("Previewing")
    report("Target: " + selected["name"])
    highlight(window, rect, turn)
    turn.check()
    current = resolve(task, window_native.controls(window))
    if current != selected:
        raise ValueError("The selected control changed during preview. Try the request again.")
    turn.state("Acting")
    result = turn.action("Invoked " + current["name"], window_native.invoke, window, current)
    turn.state("Verified")
    report(result)
    return result
