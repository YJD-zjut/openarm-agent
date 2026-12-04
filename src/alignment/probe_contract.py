"""Offline-only command/hold contracts. No transport or actuator access."""
from enum import Enum

import numpy as np


def joints(values):
    result = np.asarray(values, float)
    if result.shape != (7,) or not np.isfinite(result).all():
        raise ValueError("Expected seven finite joints")
    return result.copy()


def compare_targets(actual, reference, solved, forward):
    actual, reference, solved = map(joints, (actual, reference, solved))
    legacy = reference + solved - actual
    return {"absolute_ik_rad": solved.tolist(),
            "legacy_support_offset_rad": legacy.tolist(),
            "reference_minus_actual_rad": (reference-actual).tolist(),
            "legacy_minus_ik_xyz_m": (forward(legacy)[:3, 3]-forward(solved)[:3, 3]).tolist(),
            "decision": "absolute IK is geometric intent; support handoff not authorized"}


def support_rebase(actual, reference, kp, retained_integral, limits):
    """Candidate torque accounting only, NOT permission to write torque.

    At an atomic handoff with unchanged gravity, damping, velocity and measured
    state, replacing reference by actual removes kp*(reference-actual). A new
    dedicated support term must replace that torque, not reset integral. This
    does not prove the stationary equilibrium, contact state or stop safety.
    """
    actual, reference, kp, retained_integral, limits = map(
        joints, (actual, reference, kp, retained_integral, limits))
    if np.any(kp < 0) or np.any(limits < 0):
        raise ValueError("Negative gains or limits")
    transfer = kp*(reference-actual)
    if np.any(abs(transfer) > limits):
        raise RuntimeError("Support transfer exceeds existing allowance; no clipping")
    return {"hold_reference_rad": actual.tolist(),
            "retained_integral_nm": retained_integral.tolist(),
            "dedicated_support_nm": transfer.tolist(),
            "deployable": False}


class HoldState(str, Enum):
    BLOCKED = "blocked"
    STOP_REQUESTED = "stop_requested"
    HOLD_MONITORING = "hold_monitoring"
    HOLD_VERIFIED = "hold_verified_in_simulation"
    FAULT = "fault_requires_operator"


class StopHoldProtocol:
    """Simulation supervisor: cancel acknowledgement alone never verifies stop."""
    def __init__(self):
        self.state = HoldState.BLOCKED
        self.events = []

    def request(self, reason):
        self.state = HoldState.STOP_REQUESTED
        self.events.append({"event": "stop_requested", "reason": reason})

    def acknowledge(self, *, trajectory_retired, atomic_support, integral_frozen,
                    watchdog_available):
        if self.state != HoldState.STOP_REQUESTED:
            raise RuntimeError("No stop requested")
        if not all((trajectory_retired, atomic_support, integral_frozen, watchdog_available)):
            self.state = HoldState.FAULT
        else:
            self.state = HoldState.HOLD_MONITORING
        self.events.append({"event": "handoff_ack", "state": self.state.value})

    def observe(self, *, feedback_fresh, stable, deadline_expired=False):
        if self.state != HoldState.HOLD_MONITORING:
            raise RuntimeError("No acknowledged hold to verify")
        if not feedback_fresh or deadline_expired:
            self.state = HoldState.FAULT
        elif stable:
            self.state = HoldState.HOLD_VERIFIED
        self.events.append({"event": "hold_feedback", "state": self.state.value})


class JointArrivalGate:
    """Require fresh, continuous joint accuracy and quietness, not JTC success."""
    def __init__(self, target, tolerance_rad=.001, stable_seconds=2.,
                 span_rad=.0008, feedback_gap_seconds=.25):
        self.target = joints(target)
        parameters = [tolerance_rad, stable_seconds, span_rad, feedback_gap_seconds]
        if not np.isfinite(parameters).all() or min(parameters) <= 0:
            raise ValueError("Invalid arrival thresholds")
        self.tolerance, self.duration, self.span, self.gap = parameters
        self.samples = []
        self.last_stamp = None

    def update(self, stamp, actual):
        actual = joints(actual)
        if not np.isfinite(stamp):
            raise ValueError("Invalid timestamp")
        if self.last_stamp is not None:
            if stamp < self.last_stamp or stamp-self.last_stamp > self.gap:
                raise RuntimeError("Feedback discontinuity")
            if stamp == self.last_stamp:
                return False
        self.last_stamp = stamp
        if max(abs(actual-self.target)) > self.tolerance:
            self.samples.clear()
            return False
        self.samples.append((stamp, actual))
        while len(self.samples) > 1 and stamp-self.samples[1][0] >= self.duration:
            self.samples.pop(0)
        return bool(stamp-self.samples[0][0] >= self.duration and
                    np.ptp([q for _, q in self.samples], axis=0).max() <= self.span)
