"""Isolated R01. Trusted worker supplies dispatch, clock, topology and grants."""
from dataclasses import asdict
from r01_peer import Review, Receipt, Evidence


class Bound:
    def __init__(self, execution, revision, width, action, parts, grants, forbidden, loaded=None):
        if not execution or not revision or type(width) is not int or width < 1 or not action:
            raise ValueError("invalid dispatch")
        self.key = (execution, revision)
        self.width, self.action = width, action
        self.policy = Review(execution, revision, parts, grants, forbidden, loaded)
        self.count = 0
        self.events, self.errors, self.late = [], [], []
        self.receipt = self.first = None

    def flag(self, sample, reason):
        self.errors.append((sample, reason))
        self.first = self.first or Evidence(sample, reason, None, None)

    def scan(self, key, sample, contacts, *, final=False):
        if self.receipt:
            self.late.append((key, sample, contacts))
            return Evidence(sample, 'late', None, None)
        if key != self.key:
            self.late.append((key, sample, contacts))
            self.flag(sample, 'foreign')
            return self.first
        if contacts is None:
            self.flag(sample, 'missing_scan')
            return self.first
        if contacts:
            self.events.append((sample, tuple(contacts)))
        # Preserve positive contact facts even if time/count is inconsistent.
        for node, obj in contacts:
            part = self.policy.parts.get(node)
            reason = ('part_unknown' if not part else
                      'forbidden' if (part,self.action) in self.policy.forbidden else
                      'unbound' if not obj else
                      'not_authorized' if (part,obj,self.action) not in self.policy.allowed else None)
            if reason:
                self.first = self.first or Evidence(sample, reason, part, obj)
        if not final:
            step, sub = divmod(self.count, self.width)
            if sample != (step+1, sub+1):
                self.flag(sample, 'gap_or_duplicate')
            else:
                self.count += 1
        return self.first

    def record(self, key, sample, contacts):
        return self.scan(key, sample, contacts)

    def seal(self, key, steps, ack, tail, *, stopped=None, partial=False):
        if self.receipt:
            self.late.append((key, steps, ack, tail))
            return self.receipt
        if tail is None:
            self.flag(None, 'no_tail')
        else:
            self.scan(key, *tail, final=True)
        valid = type(steps) is int and steps >= 0
        if not valid or self.count != steps*self.width:
            self.flag(None, 'coverage')
        elif tail is not None and tail[0] != (steps, self.width+1):
            self.flag(tail[0], 'tail_identity')
        if key != self.key or ack is not True or partial:
            self.flag(None, 'unconfirmed')
        status = ('unknown' if self.errors else 'interrupted' if self.first
                  else 'segment_finished')
        self.receipt = Receipt(self.key[0], status, self.first, steps if valid else None,
                               self.policy.loaded, stopped if type(stopped) is bool else None)
        return self.receipt

    def audit(self):
        return dict(receipt=asdict(self.receipt), scans=self.count, width=self.width,
                    events=self.events, errors=self.errors, late=self.late, revision=self.key[1])
