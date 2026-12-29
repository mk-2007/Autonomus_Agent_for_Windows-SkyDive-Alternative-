"""Arm one Esc listener for the lifetime of a desktop turn."""

import ctypes
import os
import subprocess
from contextlib import contextmanager
from threading import Event, Thread

from .window_native import NATIVE


def escape_down():
    return os.name == "nt" and bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)


@contextmanager
def _native_listener(stop, report):
    ready = Event()
    closing = Event()
    process = subprocess.Popen(
        [str(NATIVE), "watch-esc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    armed = False

    def listen():
        nonlocal armed
        try:
            first = process.stdout.readline()
            if first == b"ESC\n":
                stop()
                armed = True
                return
            if first != b"READY\n":
                return
            armed = True
            ready.set()
            try:
                event = process.stdout.readline()
            except OSError:
                event = b""
            if event == b"ESC\n":
                stop()
            elif not closing.is_set():
                stop()
                report("Esc listener disconnected. The current turn was stopped.")
        finally:
            ready.set()

    worker = Thread(target=listen, daemon=True)
    worker.start()
    try:
        if not ready.wait(5) or not armed:
            raise RuntimeError("Could not arm the Rust Esc listener. Rebuild the native helper and retry.")
        yield
    finally:
        closing.set()
        process.stdin.close()
        if process.poll() is None:
            process.kill()
        process.wait()
        worker.join()
        process.stdout.close()


@contextmanager
def watch_escape(stop, report, stopped=None):
    if stopped is None and os.name == "nt" and NATIVE.is_file():
        with _native_listener(stop, report):
            yield
        return

    key_down = stopped or escape_down
    finished = Event()

    def poll():
        while not finished.wait(0.02):
            if key_down():
                stop()
                return

    worker = Thread(target=poll, daemon=True)
    worker.start()
    try:
        yield
    finally:
        finished.set()
        worker.join()
