"""Pure guards for bounded, stop-and-observe local TCP moves."""
from collections import deque

import numpy as np
from scipy.spatial.transform import Rotation


def pose_errors(actual, target):
    actual, target = np.asarray(actual, float), np.asarray(target, float)
    if actual.shape != (4, 4) or target.shape != (4, 4) or not np.isfinite([actual, target]).all():
        raise ValueError("Invalid discrete probe pose")
    return {"position_m": float(np.linalg.norm(actual[:3, 3]-target[:3, 3])),
            "z_m": float(abs(actual[2, 3]-target[2, 3])),
            "orientation_deg": float(np.rad2deg(Rotation.from_matrix(
                target[:3, :3].T@actual[:3, :3]).magnitude()))}


def error_score(errors):
    return max(errors["position_m"]/.0015, errors["z_m"]/.001,
               errors["orientation_deg"]/.5)


class DiscreteStepBudget:
    """Maintain absolute command state; bound every correction and total travel."""
    def __init__(self, reference):
        self.command = self._joints(reference).copy()
        self.origin = self.command.copy()
        self.travel = 0.
        self.rounds = 0

    @staticmethod
    def _joints(values):
        values = np.asarray(values, float)
        if values.shape != (7,) or not np.isfinite(values).all():
            raise ValueError("Expected seven finite discrete probe joints")
        return values

    def propose(self, actual, solved):
        actual, solved = self._joints(actual), self._joints(solved)
        if self.rounds >= 3:
            raise RuntimeError("Discrete correction count exhausted")
        delta = solved-actual
        # Scale the whole joint vector, preserving its local direction.
        delta *= min(1., .012/max(float(abs(delta).max()), 1e-12))
        candidate = self.command+delta
        if (max(abs(candidate-self.origin)) > .025 or
                self.travel+max(abs(delta)) > .025 or
                max(abs(candidate-actual)) > .02):
            raise RuntimeError("Discrete correction joint budget exhausted")
        return candidate

    def commit(self, candidate):
        candidate = self._joints(candidate)
        self.travel += float(max(abs(candidate-self.command)))
        self.command = candidate.copy()
        self.rounds += 1

    @staticmethod
    def require_progress(before_q, after_q, before_score, after_score):
        before_q=DiscreteStepBudget._joints(before_q)
        after_q=DiscreteStepBudget._joints(after_q)
        if max(abs(after_q-before_q)) < .00025:
            raise RuntimeError("Discrete move produced no resolved joint response")
        if not np.isfinite([before_score, after_score]).all() or after_score >= before_score-.05:
            raise RuntimeError("Discrete move did not improve target error")


class PoseSettlingMonitor:
    def __init__(self, target):
        self.target = np.asarray(target, float).copy()
        self.window = deque()
        self.last_stamp = None

    def update(self, state):
        stamp = float(state["ros_timestamp"])
        if not np.isfinite(stamp):
            raise ValueError("Invalid feedback timestamp")
        if self.last_stamp is not None:
            if stamp < self.last_stamp or stamp-self.last_stamp > .25:
                raise RuntimeError("Discrete settling feedback discontinuity")
            if stamp == self.last_stamp:
                return False
        self.last_stamp = stamp
        pose = np.asarray(state["tcp_matrix"], float)
        q = DiscreteStepBudget._joints(state["q"])
        if error_score(pose_errors(pose, self.target)) > 1:
            self.window.clear()
            return False
        self.window.append((stamp, q.copy(), pose[:3, 3].copy(), pose[:3,:3].copy()))
        while len(self.window) > 1 and stamp-self.window[1][0] >= 1.:
            self.window.popleft()
        if stamp-self.window[0][0] < 1.:
            return False
        joints = np.array([sample[1] for sample in self.window])
        xyz = np.array([sample[2] for sample in self.window])
        orientation_span=max(Rotation.from_matrix(self.window[0][3].T@sample[3]).magnitude()
                             for sample in self.window)
        return bool(np.ptp(joints, axis=0).max() <= .0015 and
                    np.linalg.norm(np.ptp(xyz, axis=0)) <= .00035 and
                    orientation_span <= np.deg2rad(.15))
