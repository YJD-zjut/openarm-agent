"""Narrow, explicitly reviewed J4 zero-code exception; no hardware I/O."""
import numpy as np
from position_code_math import intended_position_code


class J4ZeroBoundary:
    def __init__(self):
        self.closed = False

    def check(self, q, lower, upper, phase, elapsed):
        q, lower, upper = map(np.asarray, (q, lower, upper))
        if q.shape != (7,) or not np.isfinite(q).all():
            raise RuntimeError('Invalid joint feedback')
        if q[3] >= lower[3]:
            self.closed = True
        violation = (q < lower) | (q > upper)
        # This does not prove physical zero: it permits exactly one known
        # ambiguous decoded code only, before entering the strict interior.
        permitted = (not self.closed and lower[3] == 0 and
                     intended_position_code(float(q[3])) == 32767 and
                     abs(q[3] - (32767*25/65535-12.5)) < 1e-12 and
                     (phase == 'preflight' or phase == 'reentry' and 0 <= elapsed <= 1.0))
        if permitted:
            violation[3] = False
        if violation.any():
            raise RuntimeError('Actual hard joint limit violation or expired J4 boundary exception')
        return permitted
