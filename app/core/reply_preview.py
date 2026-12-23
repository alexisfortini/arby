"""Ephemeral, read-only chat preview. The original POST owns the one paid turn."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
from threading import Condition, Lock
from time import monotonic

from pydantic_core import from_json

# Isolated per request, including on the threaded Cloud Run worker. No preview
# is needed for a turn to finish or for a later client to recover its receipt.
current_preview = ContextVar("current_preview", default=None)
_active = {}
_lock = Lock()


class _Preview:
    def __init__(self):
        self.ready = Condition()
        self.text = ""
        self.done = False
        self.watching = False
        self.deadline = monotonic() + 90

    def read(self):
        # Bound the observer to one connection. Yield only new reply text,
        # never model JSON, suggestions, tool arguments or incomplete actions.
        with self.ready:
            if self.watching:
                return
            self.watching = True
        sent = 0
        try:
            while True:
                with self.ready:
                    self.ready.wait_for(lambda: self.done or len(self.text) > sent, timeout=4)
                    if monotonic() > self.deadline:
                        return
                    if self.done and len(self.text) == sent:
                        return
                    delta = self.text[sent:]
                    sent += len(delta)
                yield json.dumps(delta) + "\n"
        finally:
            with self.ready:
                self.watching = False


@contextmanager
def publish(scope, turn):
    # The scope includes the personal account AND the selected kitchen.
    channel = _Preview()
    key = scope, turn
    wire = b""

    def append(delta):
        nonlocal wire
        if not isinstance(delta, str) or len(wire) >= 65536:
            return
        wire += delta.encode("utf-8", errors="replace")[:65536-len(wire)]
        try:
            partial = from_json(wire, allow_partial="trailing-strings", cache_strings=False)
        except ValueError:
            return
        text = partial.get("reply") if isinstance(partial, dict) else None
        if isinstance(text, str) and len(text) > len(channel.text) and text.startswith(channel.text):
            with channel.ready:
                channel.text = text
                channel.ready.notify_all()

    with _lock:
        _active[key] = channel
    token = current_preview.set(append)
    try:
        yield
    finally:
        current_preview.reset(token)
        with _lock:
            _active.pop(key, None)
        with channel.ready:
            channel.done = True
            channel.ready.notify_all()


def observe(scope, turn):
    with _lock:
        channel = _active.get((scope, turn))
    return channel.read() if channel else None
