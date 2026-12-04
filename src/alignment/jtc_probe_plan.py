"""Transport-free plans for the existing JTC; never sends robot commands."""
import numpy as np

from .probe_contract import joints


def absolute_ik_plan(actual, reference, solved, forward):
    """Zero-time existing reference, absolute IK endpoint; offline candidate.

    Entry timing matches the installed-library and supported-entry observations.
    This does not prove load continuity or tracking at another pose/payload;
    physical probes remain blocked pending separately approved validation.
    """
    actual, reference, solved = map(joints, (actual, reference, solved))
    if max(abs(reference-actual)) > .01:
        raise ValueError("Initial reference/actual gap requires separate hold review")
    if max(abs(solved-reference)) > .012:
        raise ValueError("Absolute joint step exceeds existing probe bound")
    return {"frame":"absolute joint radians; TCP goals in base frame",
            "points":[{"seconds":0.,"positions":reference.tolist()},
                      {"seconds":2.7,"positions":solved.tolist()},
                      {"seconds":4.7,"positions":solved.tolist()}],
            "actual_rad":actual.tolist(),
            "reference_minus_actual_rad":(reference-actual).tolist(),
            "endpoint_xyz_m":forward(solved)[:3,3].tolist(),
            "zero_endpoint_velocity":True,
            "execution_authorized":False}


def exit_plan(*, reason, goal_status, feedback_fresh, support_confirmed):
    """Existing JTC actions, with explicit human-support requirements.

    A consumer must implement acknowledgements/timeouts and monitor actual
    feedback. This plan is not an actuator adapter or physical stop guarantee.
    """
    if goal_status not in ("active","succeeded","aborted","canceled","unknown"):
        raise ValueError("Unknown action status")
    result = {"reason":reason,"actions":[],"safe":False,
              "preserve_gravity":True,"preserve_integral":True,
              "automatic_retry":False,"execution_authorized":False}
    if not support_confirmed:
        result["actions"].append("operator_support_required_no_blind_hold")
        result["warning"] = "No automatic cancellation: measured-reference reset may remove load support; motion may remain active"
        return result
    if goal_status == "active":
        result["actions"].append("cancel_owned_active_goal_and_wait_terminal_status")
        result["warning"] = "JTC cancel resets PD reference to measured state; load support can change"
    elif goal_status == "unknown":
        result["actions"].append("query_owned_goal_status_with_deadline")
        result["actions"].append("operator_support_required_no_blind_hold")
        return result
    if not feedback_fresh or not support_confirmed:
        result["actions"].append("operator_support_required_no_blind_hold")
        return result
    if goal_status == "succeeded":
        result["actions"].append("replace_completed_endpoint_with_reviewed_measured_hold_action")
    result["actions"].append("verify_fresh_actual_reference_and_residual_drift")
    result["warning"] = result.get("warning", "Hold retains hardware gravity/integral; drift remains possible")
    return result


def resolve_exit(transport, *, reason, support_confirmed):
    """Bounded adapter contract, exercised with fakes only in this release.

    transport owns one goal and implements status/cancel/wait_terminal,
    fresh_actual, replace_hold, verify_hold and operator_fault. No cancel-all,
    torque writes, controller switching or retries. Timeouts are wall seconds.
    A future ROS binding needs separate review; none is registered here.
    """
    events = []
    try:
        if not support_confirmed:
            raise RuntimeError("Support not confirmed; no cancellation or hold replacement sent; existing target may remain active")
        status = transport.status(timeout=1.)
        if status == "active":
            transport.cancel(timeout=1.)
            status = transport.wait_terminal(timeout=2.)
            events.append("cancel_requested_terminal_status_observed")
        elif status in ("succeeded","aborted","canceled"):
            status = transport.wait_terminal(timeout=2.)
            events.append("terminal_result_observed")
        if status not in ("succeeded","aborted","canceled"):
            raise RuntimeError("Owned goal terminal status unresolved")
        actual = joints(transport.fresh_actual(max_age=.25,timeout=1.))
        if status == "succeeded":
            # Canceling a completed goal cannot replace the retained endpoint.
            transport.replace_hold(actual,timeout=2.)
            events.append("completed_endpoint_replaced")
        if not transport.verify_hold(actual,duration=10.,timeout=12.):
            raise RuntimeError("Actual hold/residual drift verification failed")
        return {"outcome":"hold_observed_not_hardware_certified","reason":reason,"events":events}
    except Exception as exc:
        transport.operator_fault(str(exc))
        return {"outcome":"operator_support_required","reason":reason,
                "error":str(exc),"events":events}


class ResidualDriftMonitor:
    """Post-arrival guard relative to its first sample, not a moving origin."""
    def __init__(self, max_joint_rad=.0008, max_tcp_m=.00035, duration=10.):
        values = [max_joint_rad,max_tcp_m,duration]
        if not np.isfinite(values).all() or min(values) <= 0:
            raise ValueError("Invalid drift bounds")
        self.joint_limit,self.tcp_limit,self.duration = values
        self.origin = None
        self.last = None

    def update(self, stamp, actual, xyz):
        q = joints(actual)
        xyz = np.asarray(xyz,float)
        if xyz.shape != (3,) or not np.isfinite(xyz).all() or not np.isfinite(stamp):
            raise ValueError("Invalid feedback")
        if self.last is not None:
            if stamp < self.last or stamp-self.last > .25:
                raise RuntimeError("Drift feedback discontinuity")
            if stamp == self.last:
                return False
        self.last = stamp
        if self.origin is None:
            self.origin = (stamp,q,xyz.copy())
        t0,q0,p0 = self.origin
        if max(abs(q-q0)) > self.joint_limit or np.linalg.norm(xyz-p0) > self.tcp_limit:
            raise RuntimeError("Post-arrival residual drift")
        return stamp-t0 >= self.duration
