"""Reference-only handoff. No images copied, implicit ACK, actor or simulator.

Make a Capture at acquisition (not callback arrival). Use a new stream for
each subscription/source. A cursor on a different stream is not a receipt.
Single owner, just as in the existing OpenArm feed or Panda ledger reader.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Capture:
    run: str
    body: str
    stream: str
    ordinal: int        # native acquisition/log order, not step or arrival time
    source: str         # immutable exposure/row ID
    evidence: str       # digest of the original evidence or reference packet
    task: Optional[str] # occurrence, not instruction text. None if unbound
    state: Optional[str]

    def __post_init__(self):
        if (not all(isinstance(s, str) and s for s in (
                self.run, self.body, self.stream, self.source, self.evidence))
                or type(self.ordinal) is not int or self.ordinal < 0
                or any(s is not None and (not isinstance(s, str) or not s)
                       for s in (self.state, self.task))):
            raise ValueError('invalid capture')


class Handoff:
    """Keep references, not a second perception, control or task engine."""
    def __init__(self, run, body, stream):
        self.origin = (run, body, stream)
        self._sources = {}
        self._order = {}
        self._receipts = {}

    def add(self, c):
        if ((c.run, c.body, c.stream) != self.origin
                or self._sources.get(c.source, c) != c
                or self._order.get(c.ordinal, c.source) != c.source):
            raise ValueError('foreign or conflicting capture')
        self._order[c.ordinal] = c.source
        self._sources[c.source] = c

    def last_for(self, task):
        """Newest acquired *under this instruction*. Not a freshness test."""
        if task is None:
            return None
        return max((v for v in self._sources.values() if v.task == task),
                   key=lambda v: v.ordinal, default=None)

    def read(self, source, *, task, state):
        c = self._sources[source]
        def same(a, b):
            return a == b if a is not None and b is not None else None
        return dict(capture=c, same_instruction=same(c.task, task),
                    same_recorded_state=same(c.state, state),
                    applicability=None, authorization=None)

    def acknowledge(self, consumer, receipt, received):
        """Caller binds exact received items to a verified wire, not a send.
        Partial delivery is a subset. No end-cursor ACK over missing IDs.
        """
        packet = tuple(received)
        if (not all(isinstance(s, str) and s for s in (consumer, receipt))
                or not packet or any(self._sources.get(c.source) != c for c in packet)):
            raise ValueError('unbound delivery')
        k = consumer, receipt
        if self._receipts.get(k, packet) != packet:
            raise ValueError('conflicting delivery')
        self._receipts[k] = packet

    def missing(self, consumer):
        got = {c.source for (who, _), packet in self._receipts.items()
               if who == consumer for c in packet}
        return [self._sources[s] for _, s in sorted(self._order.items()) if s not in got]


def contact_changes(states):
    """Endpoints of sampled changes and holes, never inferred times of contact.
    states is a stream of (first_revision,last_revision,contacts_or_None).
    Preserve both sides as pointers. Never classify loads from pad flags.
    """
    prior = None
    for first, last, flags in states:
        if first > last or (prior and first <= prior[1]):
            raise ValueError('out of order')
        if prior:
            if first != prior[1]+1 or flags is None or prior[2] is None:
                yield 'gap', prior[1], first
            elif flags != prior[2]:
                yield 'change', prior[1], first
        prior = (first, last, flags)
