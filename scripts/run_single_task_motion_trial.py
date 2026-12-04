#!/usr/bin/env python3
"""One explicitly selected free-space diagnostic; plan-only unless --execute."""
import argparse
import json
from pathlib import Path
import sys
import time
import signal
import subprocess

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from alignment.probe_ik import solve_probe_ik
from alignment.task_trial_contract import prepare_trial, check_actual_envelope, make_goal, goal_uuid_values
from controllers.serial_chain_kinematics import SerialChainKinematics

NAMES = [f"openarm_right_joint{i}" for i in range(1, 8)]
ACTION = "/right_joint_trajectory_controller/follow_joint_trajectory"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--x-mm", type=float, choices=(-2., 2.))
    modes.add_argument("--j4-only-reviewed", action="store_true")
    modes.add_argument("--j4-negative-reviewed", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--observe-only", action="store_true", help="Record 10.2s feedback only; no plan or action client")
    parser.add_argument("--can-capture", type=Path, help="Passive can0 candump evidence; never sends CAN frames")
    args = parser.parse_args()
    if args.observe_only and args.execute:
        parser.error("Read-only observation cannot execute")
    if args.output.exists():
        parser.error("Evidence output must be new")
    if args.can_capture and args.can_capture.exists():
        parser.error("CAN evidence output must be new")
    j4_mode = args.j4_only_reviewed or args.j4_negative_reviewed
    if j4_mode and args.execute and not args.can_capture:
        parser.error("J4-only execution requires synchronized passive capture")

    import rclpy
    from rclpy.node import Node
    from rclpy.action import ActionClient
    from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
    from sensor_msgs.msg import JointState
    from control_msgs.msg import JointTrajectoryControllerState, DynamicJointState
    from control_msgs.action import FollowJointTrajectory
    from action_msgs.msg import GoalStatusArray
    from moveit_msgs.srv import GetStateValidity
    from controller_manager_msgs.srv import ListControllers
    from alignment.jtc_exit_transport import JtcExitTransport

    kin = SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_d435_gravity_candidate.urdf", "right")
    rclpy.init()
    def interrupted(signum, frame):
        raise KeyboardInterrupt("Signal " + str(signum))
    signal.signal(signal.SIGTERM, interrupted)
    node = Node("single_task_motion_trial")
    latest, active = {}, set()
    handle = None
    sent = False
    cancel_attempted = False
    failed = None
    capture = None
    capture_stream = None
    stream = args.output.open("x")

    def log(event):
        stream.write(json.dumps(dict(host_monotonic=time.monotonic(), **event), allow_nan=False) + "\n")
        stream.flush()

    def stamp(msg):
        return msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9

    def actual(msg):
        if all(n in msg.name for n in NAMES) and len(msg.position) == len(msg.name):
            latest.update(q=[float(msg.position[msg.name.index(n)]) for n in NAMES],
                          full=msg, actual_stamp=stamp(msg), actual_received=time.monotonic())

    def reference(msg):
        if all(n in msg.joint_names for n in NAMES):
            latest.update(reference=[float(msg.reference.positions[msg.joint_names.index(n)]) for n in NAMES],
                          reference_stamp=stamp(msg), reference_received=time.monotonic())

    def dynamic(msg):
        latest.update(dynamic={n: dict(zip(v.interface_names, v.values))
                      for n, v in zip(msg.joint_names, msg.interface_values) if n in NAMES},
                      dynamic_stamp=stamp(msg), dynamic_received=time.monotonic())

    def status(msg):
        active.clear()
        active.update(bytes(s.goal_info.goal_id.uuid) for s in msg.status_list if s.status in (1, 2, 3))

    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                     reliability=ReliabilityPolicy.RELIABLE)
    subscriptions = [node.create_subscription(JointState, "/joint_states", actual, 10),
        node.create_subscription(JointTrajectoryControllerState,
            "/right_joint_trajectory_controller/controller_state", reference, 10),
        node.create_subscription(DynamicJointState, "/dynamic_joint_states", dynamic, 10),
        node.create_subscription(GoalStatusArray, ACTION + "/_action/status", status, qos)]

    def spin(seconds):
        rclpy.spin_once(node, timeout_sec=seconds)

    def snapshot():
        if capture is not None and capture.poll() is not None:
            raise RuntimeError("Passive CAN recorder exited")
        now = time.monotonic()
        ros = node.get_clock().now().nanoseconds / 1e9
        for field in ("actual", "reference", "dynamic"):
            ages = [now - latest[field + "_received"], ros - latest[field + "_stamp"]]
            if not np.isfinite(ages).all() or min(ages) < 0 or max(ages) > .25:
                raise RuntimeError(field + " feedback stale")
        if not np.isfinite(latest["q"] + latest["reference"]).all():
            raise RuntimeError("Nonfinite feedback")
        return dict(q=latest["q"], reference=latest["reference"], dynamic=latest["dynamic"],
                    tcp_xyz_m=kin.forward(latest["q"])[:3, 3].tolist(),
                    actual_source_stamp_sec=latest["actual_stamp"],
                    reference_source_stamp_sec=latest["reference_stamp"],
                    actual_age_sec=now-latest["actual_received"],
                    reference_age_sec=now-latest["reference_received"],
                    actual_source_age_sec=ros-latest["actual_stamp"],
                    reference_source_age_sec=ros-latest["reference_stamp"],
                    dynamic_age_sec=now-latest["dynamic_received"],
                    dynamic_source_age_sec=ros-latest["dynamic_stamp"])

    transport = JtcExitTransport(handle=None, client=None, names=NAMES, snapshot=snapshot,
        spin=spin, log=log, alert=lambda text: print("STOP UNCONFIRMED: " + text, flush=True),
        authorized=args.execute)

    def ownership():
        clients = []
        for name, ns in node.get_node_names_and_namespaces():
            if name == node.get_name() and ns == node.get_namespace():
                continue
            if any(s == ACTION + "/_action/send_goal"
                   for s, _ in node.get_client_names_and_types_by_node(name, ns)):
                clients.append(ns.rstrip("/") + "/" + name)
        if clients or node.get_publishers_info_by_topic("/right_joint_trajectory_controller/joint_trajectory") or active:
            raise RuntimeError("Other command sources or active goals: " + str(clients))

    def observe(seconds, phase, plan=None):
        end, last = time.monotonic() + seconds, None
        reverse_since = None
        rows = []
        while time.monotonic() < end:
            spin(.01)
            state = snapshot()
            if state["actual_source_stamp_sec"] == last:
                continue
            last = state["actual_source_stamp_sec"]
            log(dict(event=phase, **state))
            rows.append(state)
            if plan:
                check_actual_envelope(plan, kin, state["q"])
                if phase == "response" and plan.get("diagnostic") == "j4_only":
                    from plan_j4_response_review import check_isolation, motion_opposes_command
                    check_isolation(plan, state["q"])
                    if motion_opposes_command(plan, state["q"]):
                        if reverse_since is None:
                            reverse_since = state["actual_source_stamp_sec"]
                        if state["actual_source_stamp_sec"]-reverse_since >= .1:
                            raise RuntimeError("Sustained J4 reverse movement")
                    else:
                        reverse_since = None
                if phase == "response" and transport.status(1.) != "active":
                    raise RuntimeError("Goal became terminal before planned cancellation")
        return rows

    def stop_owned():
        nonlocal cancel_attempted
        cancel_attempted = True
        transport.cancel(timeout=1.)
        terminal = transport.wait_terminal(timeout=2.)
        if terminal != "canceled":
            raise RuntimeError("Expected owned cancellation, got " + terminal)
        log(dict(event="cancel_observed_not_stop_certification", **snapshot()))

    try:
        if args.can_capture:
            capture_stream = args.can_capture.open("x")
            capture = subprocess.Popen(["stdbuf", "-oL", "candump", "-L", "-x", "-d",
                "-r", "1048576", "can0"], stdout=capture_stream, stderr=subprocess.STDOUT)
            log(dict(event="passive_capture_started", pid=capture.pid,
                     path=str(args.can_capture), wall_timestamp=time.time()))
        deadline = time.monotonic() + 5
        while not all(k in latest for k in ("q", "reference", "dynamic")):
            if time.monotonic() > deadline:
                raise TimeoutError("Missing live feedback")
            spin(.02)
        if args.observe_only:
            samples = observe(10.2, "readonly")
            log(dict(event="readonly_observation_complete", samples=len(samples),
                     observed_active_goals=len(active), motion_sent=False))
            print("Read-only observation complete; no plan or action client created", flush=True)
            return 0
        baseline = observe(2., "baseline")
        if args.can_capture and args.can_capture.stat().st_size == 0:
            raise RuntimeError("Passive CAN capture has no frames")
        if np.max(np.ptp(np.array([s["q"] for s in baseline]), axis=0)) > .001:
            raise RuntimeError("Baseline actual joint motion exceeds .001rad")
        ownership()
        state = snapshot()
        pose = kin.forward(state["q"])
        if j4_mode:
            from plan_j4_response_review import review
            plan = review(state, kin, -.006 if args.j4_negative_reviewed else .006)
            solution = np.array(plan["target_rad"])
        else:
            delta = [(args.x_mm if args.x_mm is not None else 2.) / 1000., 0., 0.]
            solution = solve_probe_ik(kin, state["q"], pose[:3, 3]+delta, pose[:3, :3])
            plan = prepare_trial(kin, state["q"], state["reference"], solution, delta)
        log(dict(event="plan", plan=plan))

        collision = node.create_client(GetStateValidity, "/check_state_validity")
        if not collision.wait_for_service(timeout_sec=3.):
            raise RuntimeError("Collision-check service unavailable; no motion sent")
        full = latest["full"]
        for start in (state["q"], state["reference"]):
            steps = max(2, int(np.ceil(np.max(abs(solution-start))/.001))+1)
            for alpha in np.linspace(0, 1, steps):
                q = (1-alpha)*np.array(start)+alpha*solution
                if np.any(q < kin.lower_bounds+.02) or np.any(q > kin.upper_bounds-.02):
                    raise RuntimeError("Path violates joint margin")
                request = GetStateValidity.Request()
                request.robot_state.joint_state.name = list(full.name)
                request.robot_state.joint_state.position = list(full.position)
                for name, value in zip(NAMES, q):
                    request.robot_state.joint_state.position[full.name.index(name)] = float(value)
                reply = transport._wait(collision.call_async(request), 1.)
                if not reply.valid:
                    log(dict(event="collision_rejected", contacts=[str(c) for c in reply.contacts]))
                    raise RuntimeError("Model path collision; no motion sent")
        current = snapshot()
        if (np.max(abs(np.array(current["q"])-state["q"])) > .0008 or
                np.max(abs(np.array(current["reference"])-state["reference"])) > 1e-6):
            raise RuntimeError("State changed during planning")
        ownership()
        log(dict(event="path_checked", model_self_collision_only=True,
                 environment_clearance="operator_confirmed", execute_requested=args.execute))
        if not args.execute:
            print("Plan-only preflight passed; no motion sent", flush=True)
            return 0
        manager = node.create_client(ListControllers, "/controller_manager/list_controllers")
        if not manager.wait_for_service(timeout_sec=2.):
            raise RuntimeError("Controller manager unavailable")
        listing = transport._wait(manager.call_async(ListControllers.Request()), 2.)
        if not any(c.name == "right_joint_trajectory_controller" and c.state == "active"
                   for c in listing.controller):
            raise RuntimeError("JTC not active")
        transport.client = ActionClient(node, FollowJointTrajectory, ACTION)
        if not transport.client.wait_for_server(timeout_sec=1.):
            raise RuntimeError("JTC action unavailable")
        immediate = snapshot()
        ownership()
        if (np.max(abs(np.array(immediate["q"])-state["q"])) > .0008 or
                np.max(abs(np.array(immediate["reference"])-state["reference"])) > 1e-6):
            raise RuntimeError("Final state changed")
        log(dict(event="send_requested", **immediate))
        sent = True
        handle = transport._wait(transport.client.send_goal_async(make_goal(plan, NAMES)), 1.)
        if not handle.accepted:
            sent = False
            raise RuntimeError("Goal rejected")
        transport.handle = handle
        log(dict(event="owned_goal", uuid=goal_uuid_values(handle.goal_id.uuid)))
        label = "J4 -0.006rad" if args.j4_negative_reviewed else "J4 +0.006rad" if j4_mode else "X +/-2mm"
        print("One " + label +
              " goal accepted; monitoring then canceling own goal", flush=True)
        observe(8., "response", plan)
    except (Exception, KeyboardInterrupt) as exc:
        failed = str(exc) or type(exc).__name__
        log(dict(event="failure", reason=failed, send_attempted=sent))
    finally:
        if handle is not None and handle.accepted:
            try:
                stop_owned()
                observe(10.2, "post_cancel", plan)
                log(dict(event="post_cancel_recording_complete", stop_certified=False))
            except (Exception, KeyboardInterrupt) as exc:
                failed = str(exc) or type(exc).__name__
                transport.operator_fault(failed)
        elif sent:
            failed = "Send outcome unknown; goal may remain active. Operator intervention required."
            transport.operator_fault(failed)
        log(dict(event="finished", motion_sent=bool(handle and handle.accepted),
                 cancel_attempted=cancel_attempted, failure=failed))
        if capture is not None:
            if capture.poll() is None:
                capture.send_signal(signal.SIGINT)
                try:
                    capture.wait(timeout=2.)
                except subprocess.TimeoutExpired:
                    capture.kill()
                    capture.wait(timeout=2.)
            log(dict(event="passive_capture_finished", returncode=capture.returncode,
                     wall_timestamp=time.time()))
        if capture_stream is not None:
            capture_stream.close()
        stream.close()
        node.destroy_node()
        rclpy.shutdown()
    print(json.dumps(dict(output=str(args.output), failure=failed)), flush=True)
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
