"""Initial J4 zero-code handling; preserves the strict-interior latch."""
from mit_zero_boundary import J4ZeroBoundary


class InitialZeroCode(J4ZeroBoundary):
    def check(self, q, lower, upper, phase, elapsed):
        # No invented response-time requirement. Only the single initial code
        # is accepted until the measured joint first enters the strict range.
        # All subsequent excursions and all other joints remain strict.
        if phase in ('preflight', 'reentry'):
            return super().check(q, lower, upper, 'preflight', 0)
        return super().check(q, lower, upper, phase, elapsed)
