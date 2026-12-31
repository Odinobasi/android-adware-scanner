"""Thread-safe progress state shared by the scanner's background work and its windows."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, replace


def clean(text: object) -> str:
    value = str(text or "")
    if "github" in value.lower():
        value = re.sub(r"(?i)https?://\S*github\S*", "the online update server", value)
        value = re.sub(r"(?i)github", "online update server", value)
    return value


def size_text(n: float) -> str:
    n = float(n or 0)
    if n < 1024:
        return f"{int(n)} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def byte_text(done: int, total: int | None) -> str:
    if total:
        pct = min(100, int(done * 100 / total))
        return f"{size_text(done)} of {size_text(total)} ({pct}%)"
    return f"{size_text(done)} downloaded"


def content_length(response) -> int | None:
    try:
        value = int(response.headers.get("Content-Length") or 0)
    except (AttributeError, TypeError, ValueError):
        return None
    return value if value > 0 else None


@dataclass
class Snapshot:
    title: str = "Ready"
    message: str = "Ready"
    overall: float = 0.0
    current: float | None = 0.0
    active: bool = False
    failed: bool = False
    started: float = 0.0
    ended: float = 0.0

    def elapsed(self) -> float:
        if not self.started:
            return 0.0
        return max(0.0, (time.monotonic() if self.active else self.ended) - self.started)


class ProgressTracker:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = Snapshot()
        self._local = threading.local()
        self._listeners: list = []

    def snapshot(self) -> Snapshot:
        with self._lock:
            return replace(self._state)

    def begin(self, title: str, message: str | None = None) -> None:
        with self._lock:
            self._listeners.append(self._state)
            del self._listeners[:-20]
            self._state = Snapshot(
                title=clean(title),
                message=clean(message or title),
                overall=0.0,
                current=None,
                active=True,
                started=time.monotonic(),
            )

    def update(
        self,
        message: str,
        start: float,
        end: float | None = None,
        done: float | None = None,
        total: float | None = None,
        detail: str | None = None,
    ) -> None:
        """Set the current step. start/end are the overall range (0-100) assigned to this step.
        done/total give real counts; without them the current step is shown as indeterminate."""
        muted = getattr(self._local, "muted", False)
        scope = getattr(self._local, "scope", None)
        with self._lock:
            if muted or not self._state.active:
                return
            lo = float(start)
            hi = float(start if end is None else end)
            fraction = None
            if done is not None and total is not None and total > 0:
                fraction = max(0.0, min(1.0, float(done) / float(total)))
            overall = lo + (hi - lo) * (fraction or 0.0)
            if scope is not None:
                a, b, prefix = scope
                overall = a + (b - a) * overall / 100.0
                if prefix:
                    message = prefix + message
            text = clean(message)
            if detail:
                text += " — " + clean(detail)
            # Overall progress only moves forward within one operation.
            self._state.overall = max(self._state.overall, max(0.0, min(99.0, overall)))
            self._state.current = fraction
            self._state.message = text

    def finish(self, message: str = "Done", success: bool = True) -> None:
        with self._lock:
            if not self._state.active:
                return
            self._state.active = False
            self._state.ended = time.monotonic()
            self._state.failed = not success
            if success:
                self._state.overall = 100.0
                self._state.current = 1.0
            elif self._state.current is None:
                self._state.current = 0.0
            self._state.message = clean(message)

    def scope(self, start: float, end: float, prefix: str = ""):
        return _Scope(self, start, end, prefix)

    def mute(self, muted: bool = True):
        return _Mute(self, muted)


class _Scope:
    def __init__(self, tracker, start, end, prefix):
        self.t = tracker
        self.values = (float(start), float(end), prefix)

    def __enter__(self):
        self.prev = getattr(self.t._local, "scope", None)
        a, b, prefix = self.values
        if self.prev is not None:
            pa, pb, pp = self.prev
            a, b = pa + (pb - pa) * a / 100.0, pa + (pb - pa) * b / 100.0
            prefix = pp + prefix
        self.t._local.scope = (a, b, prefix)
        return self.t

    def __exit__(self, *exc):
        self.t._local.scope = self.prev
        return False


class _Mute:
    def __init__(self, tracker, muted):
        self.t = tracker
        self.muted = muted

    def __enter__(self):
        self.prev = getattr(self.t._local, "muted", False)
        self.t._local.muted = self.muted
        return self.t

    def __exit__(self, *exc):
        self.t._local.muted = self.prev
        return False


tracker = ProgressTracker()
