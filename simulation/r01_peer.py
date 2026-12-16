"""Pure, offline proposal. No runtime imports, actuator or model permissions.

The caller is an independent verifier, never a model tool. It owns the
operation-scoped mapping and permitted (part, opaque binding, action) triples.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Evidence:
    sample: tuple
    reason: str
    part: str | None
    binding: str | None

@dataclass(frozen=True)
class Receipt:
    execution: str
    status: str
    first: Evidence | None
    steps: int | None
    loaded: bool | None
    stop_confirmed: bool | None

class Review:
    """One command only. A receipt or a latch never authorizes resumption."""
    def __init__(self, execution, revision, parts, allowed, forbidden, loaded=None):
        self.execution=execution
        self.revision=revision
        self.parts=dict(parts)
        self.allowed=frozenset(allowed)
        self.forbidden=frozenset(forbidden)
        self.loaded=loaded
        self.first=None
        self.receipt=None
        self.last=None

    def record(self, sample, revision, action, contacts):
        if self.receipt is not None:raise RuntimeError('sealed')
        def flag(reason,part=None,obj=None):
            if self.first is None:self.first=Evidence(sample,reason,part,obj)
        if self.last is not None and sample<=self.last:flag('time_order')
        self.last=sample
        if not self.revision or revision!=self.revision:flag('mapping_unknown')
        if contacts is None:flag('missing_scan');return
        for node,obj in contacts:
            part=self.parts.get(node)
            if not part:flag('part_unknown')
            elif (part,action) in self.forbidden:flag('forbidden',part,obj)
            elif not obj or not action:flag('unbound',part)
            elif (part,obj,action) not in self.allowed:flag('not_authorized',part,obj)
        return self.first

    def seal(self, execution, steps, ack, tail, stopped=None):
        if execution!=self.execution:raise ValueError('wrong execution')
        if self.receipt is not None:return self.receipt
        if tail is None or type(steps)!=int or steps<0:
            ack=False
        else:
            self.record(*tail)
        status=('unknown' if ack is not True else
                'not_started' if steps==0 else
                'interrupted' if self.first else 'segment_finished')
        self.receipt=Receipt(execution,status,self.first,steps,self.loaded,stopped)
        return self.receipt
