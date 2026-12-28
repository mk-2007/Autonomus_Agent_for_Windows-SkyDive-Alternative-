"""Cancellation and effect tracking for one desktop request."""

from contextlib import contextmanager
from threading import RLock
from uuid import uuid4


class TurnCancelled(RuntimeError):
    pass


class Turn:
    def __init__(self, report=print):
        self.id = uuid4().hex
        self._lock = RLock()
        self._cancelled = False
        self._waiters = set()
        self._effects = []
        self._report = report
        self._in_flight = None
        self.status = "Ready"

    @property
    def cancelled(self):
        with self._lock:
            return self._cancelled

    @property
    def effects(self):
        with self._lock:
            return tuple(self._effects)

    def cancel(self):
        with self._lock:
            if self._cancelled:
                return
            self._cancelled = True
            for waiter in self._waiters:
                waiter.set()
            self.status = "Stopped"
            if self._in_flight:
                self._report("Stop requested during: " + self._in_flight)

    def check(self):
        if self.cancelled:
            raise TurnCancelled("Turn stopped.")

    @contextmanager
    def wake_on_cancel(self, event):
        with self._lock:
            self.check()
            self._waiters.add(event)
        try:
            yield
        finally:
            with self._lock:
                self._waiters.discard(event)

    def state(self, label):
        with self._lock:
            self.check()
            self.status = label
            self._report(label)

    def note(self, observation):
        with self._lock:
            self._effects.append(observation)

    def action(self, label, callback, *args):
        # Admission and cancellation share a lock. An admitted native call can
        # finish after Stop; its outcome stays attached to this turn.
        with self._lock:
            self.check()
            self._in_flight = label
        try:
            value = callback(*args)
        except Exception:
            self.note("Outcome unverified: " + label)
            self.check()
            raise
        else:
            self.note(label)
        finally:
            with self._lock:
                self._in_flight = None
        self.check()
        return value
