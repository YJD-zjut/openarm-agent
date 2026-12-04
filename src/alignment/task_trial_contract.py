"""Bounded one-trial helpers. No actuator, ROS node or controller changes."""
import numpy as np
from scipy.spatial.transform import Rotation

from .probe_contract import joints
from .jtc_probe_plan import absolute_ik_plan


def goal_uuid_values(uuid):
    """ROS UUID elements may be numpy uint8, not JSON-native integers."""
    values = [int(value) for value in uuid]
    if len(values) != 16 or any(value < 0 or value > 255 for value in values):
        raise ValueError("Expected a 16-byte goal UUID")
    return values


def prepare_trial(kin, actual, reference, solution, delta_m):
    actual,reference,solution=map(joints,(actual,reference,solution))
    delta=np.asarray(delta_m,float)
    if delta.shape!=(3,) or not np.isfinite(delta).all() or delta[1]!=0 or delta[2]!=0 or abs(delta[0])!=.002:
        raise ValueError("This first block permits only one signed2mm X command")
    origin=kin.forward(actual); target=kin.forward(solution)
    if np.linalg.norm(target[:3,3]-origin[:3,3]-delta)>.00015:
        raise ValueError("Absolute endpoint differs from intended actual-relative step")
    if Rotation.from_matrix(origin[:3,:3].T@target[:3,:3]).magnitude()>np.deg2rad(.15):
        raise ValueError("Orientation must remain fixed")
    plan=absolute_ik_plan(actual,reference,solution,kin.forward)
    # Keep the finite target active long enough to cancel before success.
    # No repeated target updates, integral offsets or catch-up are introduced.
    plan["points"]=[dict(seconds=0.,positions=reference.tolist()),
                    dict(seconds=2.5,positions=solution.tolist()),
                    dict(seconds=20.,positions=solution.tolist())]
    plan.update(command_delta_m=delta.tolist(),origin_xyz_m=origin[:3,3].tolist(),
                origin_rotation=origin[:3,:3].tolist(),actual_rad=actual.tolist(),
                reference_rad=reference.tolist(),solution_rad=solution.tolist())
    return plan


def check_actual_envelope(plan, kin, actual):
    actual=joints(actual); pose=kin.forward(actual)
    if not kin.within_limits(actual): raise RuntimeError("Actual joint outside limits")
    if np.linalg.norm(pose[:3,3]-plan["origin_xyz_m"])>.006:
        raise RuntimeError("Actual TCP exceeded6mm inspected free-space envelope")
    if Rotation.from_matrix(np.array(plan["origin_rotation"]).T@pose[:3,:3]).magnitude()>np.deg2rad(1):
        raise RuntimeError("Actual orientation changed by more than1deg")
    if np.max(abs(actual-np.array(plan["solution_rad"])))>.02:
        raise RuntimeError("Actual joint tracking gap exceeded0.02rad")


def make_goal(plan,names):
    from control_msgs.action import FollowJointTrajectory
    from trajectory_msgs.msg import JointTrajectoryPoint
    goal=FollowJointTrajectory.Goal()
    goal.trajectory.joint_names=list(names)
    for row in plan["points"]:
        point=JointTrajectoryPoint()
        point.positions=joints(row["positions"]).tolist(); point.velocities=[0.]*7
        point.time_from_start.sec=int(row["seconds"])
        point.time_from_start.nanosec=round((row["seconds"]-int(row["seconds"]))*1e9)
        goal.trajectory.points.append(point)
    return goal
