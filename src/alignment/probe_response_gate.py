"""Bound additional command lead without resetting load-supporting references."""
import numpy as np


class ProbeResponseGate:
    def __init__(self, reference, actual, max_lead_rad=.0015, timeout_sec=1.5):
        self.initial_gap = np.asarray(reference) - np.asarray(actual)
        self.max_lead = max_lead_rad
        self.timeout = timeout_sec
        self.blocked_since = None

    def allow(self, candidate, actual, now):
        gap = np.asarray(candidate) - np.asarray(actual)
        if not np.isfinite(gap).all():
            raise RuntimeError("Nonfinite probe response feedback")
        # Preserve the starting support offset, but never expand it without
        # measured motion. Bound both total and additional signed lead.
        allowed = (np.all(abs(gap) <= abs(self.initial_gap) + self.max_lead)
                   and np.all(abs(gap - self.initial_gap) <= self.max_lead))
        if allowed:
            self.blocked_since = None
            return True
        if self.blocked_since is None:
            self.blocked_since = now
        if now - self.blocked_since >= self.timeout:
            raise RuntimeError("Probe response timeout: command lead did not clear")
        return False
