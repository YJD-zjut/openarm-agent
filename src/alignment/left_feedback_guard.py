"""Passive left-arm state checks; this module never commands a robot."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class LeftFeedbackGuard:
    reference_rad: tuple[float, ...]
    max_age_sec: float
    max_deviation_rad: float

    def __post_init__(self):
        if (len(self.reference_rad) != 7 or
                not all(math.isfinite(value) for value in self.reference_rad) or
                not math.isfinite(self.max_age_sec) or self.max_age_sec <= 0 or
                not math.isfinite(self.max_deviation_rad) or self.max_deviation_rad <= 0):
            raise ValueError('Invalid left-arm reference or guard bounds')

    def check(self, now, feedback):
        """Return a diagnostic reason; None means only that these checks pass.

        feedback maps motor number 1..7 to (monotonic timestamp, state, position).
        A valid result does not establish collision clearance or stop the robot.
        """
        if not math.isfinite(now):
            return 'invalid_time'
        for motor in range(1, 8):
            if motor not in feedback:
                return f'missing_feedback_j{motor}'
            timestamp, state, position = feedback[motor]
            if not math.isfinite(timestamp) or not math.isfinite(position):
                return f'invalid_feedback_j{motor}'
            if timestamp > now or now - timestamp > self.max_age_sec:
                return f'stale_feedback_j{motor}'
            if state != 0:
                return f'left_motor_not_disabled_j{motor}'
            if abs(position - self.reference_rad[motor - 1]) > self.max_deviation_rad:
                return f'left_moved_j{motor}'
        return None
