"""Position-window contact confirmation; latched targets never resume pushing."""
import math


class ContactLatch:
    def __init__(self, threshold, persistence=.4, window=.15, span=math.radians(.1), effort_resolution=0.):
        if not math.isfinite(effort_resolution) or not 0 <= effort_resolution <= threshold*.05:
            raise ValueError('Invalid effort quantization resolution')
        self.threshold, self.persistence, self.window, self.span = threshold, persistence, window, span
        self.hold_threshold = threshold - 2*effort_resolution
        self.samples = []
        self.frozen = False
        self.since = None
        self.started = None

    def update(self, stamp, position, signed_effort, moved):
        if not all(math.isfinite(v) for v in (stamp, position, signed_effort)):
            raise RuntimeError('Invalid contact feedback')
        if self.samples and stamp <= self.samples[-1][0]:
            raise RuntimeError('Contact feedback time did not advance')
        self.samples.append((stamp, position))
        while len(self.samples) > 2 and self.samples[1][0] <= stamp-self.window:
            self.samples.pop(0)
        stable = (stamp-self.samples[0][0] >= self.window-1e-9 and
                  max(q for _, q in self.samples)-min(q for _, q in self.samples) <= self.span)
        threshold = self.hold_threshold if self.frozen else self.threshold
        contact = moved and stable and signed_effort > threshold
        if contact and not self.frozen:
            self.frozen, self.started = True, stamp
        if self.frozen:
            self.since = (stamp if self.since is None else self.since) if contact else None
            if self.since is not None and stamp-self.since >= self.persistence-1e-9:
                return True
            if stamp-self.started > max(.8, self.persistence*2):
                raise RuntimeError('Latched contact not confirmed; no further push permitted')
        return False
