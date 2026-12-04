"""Stage-A-only orchestration over an injected transport, with no ROS I/O.

This is deliberately separate from resolve_exit: a successful-action race
must never send a stage-B measured-hold replacement.
"""
import numpy as np

from .probe_contract import joints
from .stage_a_preflight import review


def review_supported_start(samples, forward, *, reviewed_sample,
                           topic_publishers, action_clients, support_confirmed):
    result = review(samples, forward, topic_publishers=topic_publishers,
                    action_clients=action_clients)
    reasons = list(result["reasons"])
    if not support_confirmed:
        reasons.append("independent support not confirmed")
    # This specific experiment reviews the gap rather than declaring it an
    # accurate starting state. All other original preflight failures remain.
    old_q = joints(reviewed_sample["actual_rad"])
    old_ref = joints(reviewed_sample["reference_rad"])
    try:
        names = [f"openarm_right_joint{i}" for i in range(1,8)]
        if set(reviewed_sample["dynamic"]) != set(names):
            raise ValueError("Review requires all seven compensation states")
        if samples:
            q = np.array([joints(s["actual_rad"]) for s in samples])
            ref = np.array([joints(s["reference_rad"]) for s in samples])
            if np.max(abs(q-old_q)) > .0008:
                raise ValueError("actual posture differs from reviewed support condition")
            if np.max(abs(ref-old_ref)) > 1e-6:
                raise ValueError("reference differs from reviewed support condition")
            keys = ("mit_kp", "mit_kd", "integral_torque")
            expected = np.array([[reviewed_sample["dynamic"][n][k] for k in keys]
                                 for n in names],float)
            values = np.array([[[s["dynamic"][n][k] for k in keys] for n in names]
                               for s in samples],float)
            if (not np.isfinite(expected).all() or not np.isfinite(values).all()
                    or np.max(abs(values-expected)) > 1e-6):
                raise ValueError("gain or retained integral differs from review")
            targets = np.array([[s["dynamic"][n]["mit_position_command"] for n in names]
                                for s in samples],float)
            if not np.isfinite(targets).all() or np.max(abs(targets-old_ref)) > 1e-6:
                raise ValueError("MIT target differs from reviewed reference")
    except (KeyError, TypeError, ValueError) as exc:
        reasons.append(str(exc))
    if not reasons or reasons == ["reference/actual gap requires supported review"]:
        if support_confirmed:
            reasons = []
    return {**result, "eligible":not reasons, "execution_authorized":False,
            "experiment":"supported_reference_handoff_not_zero_physical_motion",
            "reasons":reasons, "original_stage_a_eligible":result["eligible"]}


def constant_reference_goal(names, reference):
    from control_msgs.action import FollowJointTrajectory
    from trajectory_msgs.msg import JointTrajectoryPoint
    if len(names) != 7 or len(set(names)) != 7:
        raise ValueError("Seven unique joint names required")
    reference = joints(reference)
    goal = FollowJointTrajectory.Goal()
    goal.trajectory.joint_names = list(names)
    # A delayed first point lets closed-loop JTC interpolate from measured
    # position, temporarily replacing the reviewed supporting reference.
    # Installed-library regression covers the zero-time constant entry.
    for sec, nsec in ((0, 0), (4, 0)):
        point = JointTrajectoryPoint()
        point.positions = reference.tolist()
        point.velocities = [0.]*7
        point.time_from_start.sec, point.time_from_start.nanosec = sec, nsec
        goal.trajectory.points.append(point)
    return goal


def run_supported_cancel(transport, *, authorized=False):
    """One owned goal, one cancel, no retries or replacement, fake-tested.

    send_constant performs final live preflight and owns any returned handle.
    observe_active must monitor feedback for0.5s and capture a pre-cancel
    transition anchor. verify_hold must enforce both transition and drift.
    A fault does NOT mean the motor stopped; hardware support is independent.
    """
    events = []
    if not authorized:
        return {"outcome":"not_authorized", "events":events}
    try:
        transport.send_constant(timeout=2.)
        events.append("constant_reference_goal_accepted")
        transport.observe_active(seconds=.5)
        if transport.status(timeout=1.) != "active":
            raise RuntimeError("Stage A requires an active owned goal")
        anchor = joints(transport.fresh_actual(max_age=.25, timeout=1.))
        transport.cancel(timeout=1.)
        terminal = transport.wait_terminal(timeout=2.)
        events.append("terminal_"+terminal)
        if terminal != "canceled":
            raise RuntimeError("Stage A requires CANCELED; no stage-B replacement allowed")
        if not transport.verify_hold(anchor, duration=10., timeout=12.):
            raise RuntimeError("Transition/hold observation failed")
        return {"outcome":"supported_cancel_observed_not_unsupported_hold_certified",
                "events":events}
    except Exception as exc:
        transport.operator_fault(str(exc))
        return {"outcome":"operator_support_required", "error":str(exc),
                "events":events, "motion_stopped":False}
