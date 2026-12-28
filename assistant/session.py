"""Interactive interruption at action boundaries for a desktop or voice request."""

import ctypes
import os
from concurrent.futures import Future
from threading import Event, Thread
from time import sleep

from .desktop import run_desktop
from .provider import generate
from .turn import Turn, TurnCancelled
from .voice import clean_task, voice_turn


def interruptible_read(turn, read, *args):
    """Let a stopped turn abandon a read-only inference result."""
    turn.check()
    result = Future()

    def work():
        try:
            turn.check()
            value = read(*args)
        except Exception as error:
            result.set_exception(error)
        else:
            result.set_result(value)

    ready = Event()
    result.add_done_callback(lambda _: ready.set())
    with turn.wake_on_cancel(ready):
        Thread(target=work, daemon=True).start()
        ready.wait()
        turn.check()
    return result.result()


def escape_down():
    return os.name == "nt" and bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)


def run_session(task=None, *, ask=input, report=print, stopped=escape_down,
                desktop=run_desktop, voice=voice_turn, redirect=True, voice_destination=None):
    """A successful one-shot invocation exits. An interrupted one accepts a redirect."""
    while True:
        turn = Turn(report=report)
        finished = Event()
        awaiting_input = Event()

        def review(prompt):
            awaiting_input.set()
            try:
                turn.check()
                reply = ask(prompt)
                turn.check()
                return reply
            finally:
                awaiting_input.clear()

        def watch():
            while not finished.wait(0.02):
                if stopped():
                    turn.cancel()
                    if awaiting_input.is_set():
                        report("Stopped. Press Enter to leave this prompt and enter a replacement.")
                    return

        def execute(command):
            def plan(*args):
                return interruptible_read(turn, generate, *args)
            desktop(command, turn=turn, plan=plan, report=report)

        report("Esc stops this task. After stopping, you can type or speak a correction.")
        watcher = Thread(target=watch, daemon=True)
        watcher.start()
        try:
            if task is None:
                voice(execute=execute, ask=review, report=report, turn=turn,
                      read=lambda fn, *args: interruptible_read(turn, fn, *args),
                      **({"destination": voice_destination} if voice_destination else {}))
            else:
                execute(task)
            turn.check()
            return
        except TurnCancelled:
            turn.cancel()
        finally:
            finished.set()
            watcher.join()
        report("Stopped. " + ("Effects: " + " | ".join(turn.effects) if turn.effects else "No recorded effects."))
        if not redirect:
            while stopped():
                sleep(0.02)
            return
        replacement = clean_task(ask("Type a replacement, /voice to dictate, or Enter to finish: "))
        if not replacement:
            return
        if stopped():
            report("Release Esc to begin the replacement task.")
            while stopped():
                sleep(0.02)
        task = None if replacement.casefold() == "/voice" else replacement
