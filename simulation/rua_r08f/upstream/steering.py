# Extracted from PyRUA-Lean skydive/reflex.py (Apache-2.0). See README.md.
from __future__ import annotations

import collections
import math
import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PreemptionEvent:
    """One live interruption or Tier-0 reflex trigger."""

    kind: str  # "user_steer" | "safety_stop" | "grasp_slip" | "target_moved" | "stall"
    message: str
    timestamp: float = field(default_factory=time.perf_counter)
    data: dict[str, Any] = field(default_factory=dict)


class TurnPreempted(BaseException):
    """Soft preemption of the current Python cell / motion primitive.

    Subclasses ``BaseException`` (just like ``EpisodeFinished``) so bare ``except Exception:``
    inside model-written Python cells cannot accidentally swallow a live human redirect or
    emergency safety stop! Unlike ``EpisodeFinished``, the episode continues immediately on
    the next replanned turn.
    """

    def __init__(self, event: PreemptionEvent) -> None:
        super().__init__(f"{event.kind}: {event.message}")
        self.event = event


class SteeringChannel:
    """Thread-safe full-duplex steering & interruption queue (the ``ctrl`` channel)."""

    def __init__(self, gate: ReleaseGate | None = None) -> None:
        self._lock = threading.Lock()
        self._queue: collections.deque[PreemptionEvent] = collections.deque()
        self.preempt_flag = threading.Event()
        self.gate = gate
        self.history: list[PreemptionEvent] = []
        self._pending_transcripts = 0
        self._transcript_ready = threading.Event()
        self._transcript_ready.set()

    def begin_pending_transcript(self) -> None:
        """Mark that an asynchronous Phase-2 ASR transcript is in-flight for a Phase-1 preempt."""
        with self._lock:
            self._pending_transcripts += 1
            self._transcript_ready.clear()

    def resolve_pending_transcript(
        self,
        text: str | None = None,
        *,
        replace_event: PreemptionEvent | None = None,
        is_fallback: bool = False,
    ) -> None:
        """Attach a finished Phase-2 ASR transcript to the queued event and release the barrier."""
        with self._lock:
            if text:
                updated = False
                if replace_event is not None:
                    new_q: collections.deque[PreemptionEvent] = collections.deque()
                    for ev in self._queue:
                        if not updated and ev is replace_event:
                            new_data = dict(ev.data)
                            new_data["transcript_resolved"] = True
                            new_ev = PreemptionEvent(
                                kind=ev.kind,
                                message=str(text),
                                timestamp=ev.timestamp,
                                data=new_data,
                            )
                            new_q.append(new_ev)
                            updated = True
                        else:
                            new_q.append(ev)
                    self._queue = new_q
                    for i in range(len(self.history) - 1, -1, -1):
                        if self.history[i] is replace_event:
                            new_data = dict(replace_event.data)
                            new_data["transcript_resolved"] = True
                            self.history[i] = PreemptionEvent(
                                kind=replace_event.kind,
                                message=str(text),
                                timestamp=replace_event.timestamp,
                                data=new_data,
                            )
                            break
                # Only enqueue a late follow-up redirect if ASR produced a real (non-fallback)
                # transcript after the barrier already timed out — never double-preempt on error!
                if not updated and not is_fallback:
                    ev = PreemptionEvent(
                        kind="user_steer",
                        message=str(text),
                        data={"transcript_resolved": True},
                    )
                    self._queue.append(ev)
                    self.history.append(ev)
                    self.preempt_flag.set()
            if self._pending_transcripts > 0:
                self._pending_transcripts -= 1
            if self._pending_transcripts == 0:
                self._transcript_ready.set()

    def wait_pending_transcript(self, timeout_s: float = 2.0) -> bool:
        """Wait for any in-flight Phase-2 ASR transcript to attach before Turn k+1 drains steering."""
        if self._transcript_ready.is_set():
            return True
        return self._transcript_ready.wait(timeout=max(0.0, float(timeout_s)))

    def push_steering(self, text: str, **data: Any) -> PreemptionEvent:
        """Inject a live human steering / redirect instruction at any moment."""
        ev = PreemptionEvent(kind="user_steer", message=str(text), data=dict(data))
        with self._lock:
            self._queue.append(ev)
            self.history.append(ev)
            self.preempt_flag.set()
        return ev

    def push_safety_stop(self, reason: str, **data: Any) -> PreemptionEvent:
        """Raise an immediate safety hazard stop (blocks further motion until cleared)."""
        if self.gate is not None:
            self.gate.raise_hazard(reason)
        ev = PreemptionEvent(kind="safety_stop", message=str(reason), data=dict(data))
        with self._lock:
            self._queue.append(ev)
            self.history.append(ev)
            self.preempt_flag.set()
        return ev

    def clear_safety_stop(self, note: str = "hazard cleared; you may resume") -> None:
        if self.gate is not None:
            self.gate.clear_hazard()
        # Note: clearing a hazard does NOT necessarily preempt an already-stopped turn;
        # it allows the resumed turn to proceed cleanly.
        self.history.append(PreemptionEvent(kind="safety_clear", message=note))

    def push_reflex(self, kind: str, message: str, **data: Any) -> PreemptionEvent:
        ev = PreemptionEvent(kind=kind, message=message, data=dict(data))
        with self._lock:
            self._queue.append(ev)
            self.history.append(ev)
            self.preempt_flag.set()
        return ev

    def has_pending(self) -> bool:
        return self.preempt_flag.is_set()

    def peek(self) -> PreemptionEvent | None:
        with self._lock:
            return self._queue[0] if self._queue else None

    def drain(self) -> list[PreemptionEvent]:
        with self._lock:
            items = list(self._queue)
            self._queue.clear()
            self.preempt_flag.clear()
            return items
