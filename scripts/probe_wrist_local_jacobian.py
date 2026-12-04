#!/usr/bin/env python3
"""Staged XY-only probe. Commands absolute origin-relative goals through local IK/JTC."""
import argparse
import copy
import fcntl
import json
from pathlib import Path
import subprocess
import select
import sys
import time

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import JointState
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance, JointTrajectoryControllerState, DynamicJointState
from trajectory_msgs.msg import JointTrajectoryPoint
from moveit_msgs.srv import GetStateValidity
from builtin_interfaces.msg import Duration

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
sys.path.insert(0, str(ROOT))
from controllers.serial_chain_kinematics import SerialChainKinematics
from alignment.probe_ik import solve_probe_ik
from alignment.probe_response_gate import ProbeResponseGate
from alignment.discrete_probe import DiscreteStepBudget, PoseSettlingMonitor, pose_errors, error_score


class Probe(Node):
    def __init__(self, folder, hold_shoulder=False, feedback_servo=False, discrete_feedback=False):
        super().__init__("probe_wrist_local_jacobian")
        self.folder = folder
        self.kin = SerialChainKinematics.from_urdf_file(ROOT/"generated/v10_bimanual_stock_gravity.urdf", "right")
        self.names = self.kin.joint_names
        self.msg = None
        self.received = 0.
        self.hold_shoulder = hold_shoulder
        self.feedback_servo = feedback_servo
        self.discrete_feedback = discrete_feedback
        self.reference = None
        self.reference_received = 0.
        self.persistent = None
        self.servo_target = None
        self.servo_origin = None
        self.servo_pending = None
        self.servo_next = 0.
        self.servo_trace = []
        self.capture_feedback_traces = {}
        self.validation_expiries = 0
        self.response_gate = None
        self.response_wait_trace = []
        self.jtc_response_trace = []
        self.response_trace_active = False
        self.response_trace_next = 0.
        self.compensation_snapshot = None
        self.compensation_received = None
        self.reference_ros_timestamp = None
        self.create_subscription(JointState, "/joint_states", self.on_state, 10)
        self.create_subscription(JointTrajectoryControllerState,
                                 "/right_joint_trajectory_controller/controller_state", self.on_reference, 10)
        self.create_subscription(DynamicJointState, "/dynamic_joint_states", self.on_compensation, 10)
        self.action = ActionClient(self, FollowJointTrajectory, "/right_joint_trajectory_controller/follow_joint_trajectory")
        self.validity = self.create_client(GetStateValidity, "/check_state_validity")

    def on_state(self, msg):
        if all(n in msg.name for n in self.names):
            self.msg, self.received = msg, time.monotonic()
            if self.response_trace_active and self.received >= self.response_trace_next:
                self.jtc_response_trace.append({"received_monotonic":self.received,
                    "ros_timestamp":msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,
                    "actual_rad":[msg.position[msg.name.index(n)] for n in self.names],
                    "controller_reference_rad":copy.deepcopy(self.reference),
                    "reference_ros_timestamp":self.reference_ros_timestamp,
                    "compensation":copy.deepcopy(self.compensation_snapshot),
                    "compensation_age_sec":None if self.compensation_received is None else self.received-self.compensation_received,
                    "reference_age_sec":self.received-self.reference_received})
                self.response_trace_next=self.received+.02

    def on_reference(self, msg):
        if all(n in msg.joint_names for n in self.names) and len(msg.reference.positions) == len(msg.joint_names):
            self.reference = [msg.reference.positions[msg.joint_names.index(n)] for n in self.names]
            self.reference_received = time.monotonic()
            self.reference_ros_timestamp = msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9

    def on_compensation(self, msg):
        self.compensation_received = time.monotonic()
        self.compensation_snapshot = {
            "ros_timestamp":msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,
            "interfaces":{name:dict(zip(values.interface_names,values.values))
                          for name,values in zip(msg.joint_names,msg.interface_values)
                          if name in self.names},
            "note":"Reported interfaces only; effort is not assumed to be commanded total torque"}

    def spin(self, timeout=.05):
        rclpy.spin_once(self,timeout_sec=timeout)
        if self.persistent is not None:
            self.servo_tick()

    def start_persistent(self):
        raise RuntimeError("Physical probes suspended: stop/support handoff is not validated")
        from src.teleop.right_arm_servo import RightArmServo
        config = dict(servo_linear_gain=2.,servo_angular_gain=2.,servo_max_linear_speed_mps=.001,
                      servo_max_angular_speed_radps=.02,servo_max_joint_speed_radps=.025,
                      servo_damping=.02,servo_position_tolerance_m=.0005,
                      servo_orientation_tolerance_rad=.0035,servo_minimum_singular_value=.0001,
                      servo_velocity_smoothing=.4,servo_update_period_sec=.05,
                      servo_command_horizon_sec=.15,servo_watchdog_stop_sec=.45,
                      joint_limit_margin_rad=.02,joint_delta_limit_rad=.025)
        servo=RightArmServo(self,config,self.kin)
        servo.active_controller=servo._find_active_controller()
        servo.publisher=servo.publishers[servo.active_controller]
        state=self.stable()
        if self.reference is None or time.monotonic()-self.reference_received > .25:
            raise RuntimeError("Fresh controller reference required for continuous hold")
        reference=np.array(self.reference)
        if not np.isfinite(reference).all() or np.max(abs(reference-state["q"])) > .02:
            raise RuntimeError("Continuous-hold initial reference gap too large")
        if not self.validity.wait_for_service(timeout_sec=3):
            raise RuntimeError("Collision checker unavailable")
        servo.commanded_joints=reference.copy()
        servo.filtered_velocity=np.zeros(7)
        servo.active=True
        self.servo_origin=np.array(state["tcp_matrix"])
        self.servo_target=self.servo_origin.copy()
        self.servo_command_start=reference.copy()
        self.response_gate=ProbeResponseGate(reference, state["q"])
        self.persistent=servo

    def stop_persistent(self):
        if self.persistent is not None:
            self.persistent._publish_hold(self.persistent.commanded_joints)
            self.persistent.active=False
            self.persistent=None
        (self.folder/"continuous_servo_trace.json").write_text(json.dumps(self.servo_trace,indent=2))
        (self.folder/"response_wait_trace.json").write_text(json.dumps(self.response_wait_trace,indent=2))
        for label,trace in self.capture_feedback_traces.items():
            (self.folder/f"{label}_feedback_trace.json").write_text(json.dumps(trace,indent=2))

    def servo_tick(self):
        servo=self.persistent
        state=self.snapshot()
        q=np.array(state["q"])
        actual=np.array(state["tcp_matrix"])
        angle=np.rad2deg(Rotation.from_matrix(self.servo_origin[:3,:3].T@actual[:3,:3]).magnitude())
        if np.linalg.norm(actual[:2,3]-self.servo_origin[:2,3]) > .006 or abs(actual[2,3]-self.servo_origin[2,3]) > .002 or angle > 1.:
            raise RuntimeError("Continuous hold actual pose left local envelope")
        if self.servo_pending is not None:
            pending=self.servo_pending
            if time.monotonic()-pending["started"] > .3:
                # Never publish an old candidate after a scheduling/I/O gap.
                # The existing watchdog stops at the previously checked command.
                self.servo_pending=None
                self.validation_expiries+=1
                if self.validation_expiries >= 3:
                    raise RuntimeError("Continuous collision validation repeatedly timed out")
                return
            if not all(f.done() for f in pending["futures"]):
                return
            if not all(f.result() is not None and f.result().valid for f in pending["futures"]):
                raise RuntimeError("Continuous servo command collision")
            if np.max(abs(pending["stop"]-q)) > .025:
                raise RuntimeError("Continuous servo reference gap grew during validation")
            if not self.response_allows(pending["stop"], state):
                self.servo_pending=None
                servo.filtered_velocity=np.zeros(7)
                return
            servo.publish(pending["q"],pending["target"])
            self.validation_expiries=0
            self.servo_pending=None
            self.servo_next=time.monotonic()+.01
            self.servo_trace.append({"state":state,"target_matrix":self.servo_target.tolist(),
                                     "controller_reference_rad":copy.deepcopy(self.reference),
                                     "reference_age_sec":time.monotonic()-self.reference_received,
                                     "command_rad":servo.commanded_joints.tolist()})
            return
        if time.monotonic() < self.servo_next:
            return
        velocity=servo.policy.compute(q,self.servo_target).joint_velocity
        filtered=.4*velocity+.6*servo.filtered_velocity
        first=servo.commanded_joints+filtered*.05
        stop=first+filtered*.15
        if not self.response_allows(stop, state):
            servo.filtered_velocity=np.zeros(7)
            return
        if np.max(abs(stop-self.servo_command_start)) > .04 or np.max(abs(stop-q)) > .025:
            raise RuntimeError("Continuous servo joint-command allowance exhausted")
        futures=[]
        for ratio in (0.,.5,1.):
            requested=servo.commanded_joints+ratio*(stop-servo.commanded_joints)
            if not self.kin.within_limits(requested,.02) or np.linalg.norm(self.kin.forward(requested)[:3,3]-self.servo_origin[:3,3]) > .015:
                raise RuntimeError("Continuous servo command outside model envelope")
            req=GetStateValidity.Request()
            req.group_name="right_arm"
            req.robot_state.joint_state=copy.deepcopy(self.msg)
            req.robot_state.is_diff=False
            for n,value in zip(self.names,requested):
                req.robot_state.joint_state.position[req.robot_state.joint_state.name.index(n)]=float(value)
            futures.append(self.validity.call_async(req))
        self.servo_pending={"q":q,"target":self.servo_target.copy(),"stop":stop,
                            "started":time.monotonic(),"futures":futures}

    def response_allows(self, candidate, state):
        if self.response_gate is None:
            raise RuntimeError("Probe response gate not initialized")
        if self.reference is None or time.monotonic()-self.reference_received > .25:
            raise RuntimeError("Stale controller reference during probe")
        allowed=self.response_gate.allow(candidate, state["q"], time.monotonic())
        if not allowed:
            self.response_wait_trace.append({"state":state,
                "candidate_rad":np.asarray(candidate).tolist(),
                "command_rad":self.persistent.commanded_joints.tolist(),
                "controller_reference_rad":copy.deepcopy(self.reference)})
        return allowed

    def persistent_move(self, target_xyz, rotation):
        raise RuntimeError("Physical probes suspended: stop/support handoff is not validated")
        before=self.stable()
        actual=np.array(before["tcp_matrix"])
        if np.linalg.norm(target_xyz[:2]-actual[:2,3]) > .0035 or abs(target_xyz[2]-actual[2,3]) > .001:
            raise RuntimeError("Continuous servo target exceeds local XY/Z step")
        self.servo_target=np.eye(4)
        self.servo_target[:3,:3],self.servo_target[:3,3]=rotation,target_xyz
        self.servo_pending=None
        started=time.monotonic()
        arrived=None
        while time.monotonic()-started < 20:
            self.spin(.01)
            state=self.snapshot()
            t=np.array(state["tcp_matrix"])
            pos=np.linalg.norm(t[:3,3]-target_xyz)
            angle=np.rad2deg(Rotation.from_matrix(rotation.T@t[:3,:3]).magnitude())
            if pos <= .0005 and angle <= .2:
                if arrived is None:arrived=time.monotonic()
                if time.monotonic()-arrived >= 1:break
            else:arrived=None
        else:
            raise RuntimeError("Continuous servo did not converge before timeout")
        after=self.stable()
        t=np.array(after["tcp_matrix"])
        errors={"position_m":float(np.linalg.norm(t[:3,3]-target_xyz)),"z_m":float(abs(t[2,3]-target_xyz[2])),
                "orientation_deg":float(np.rad2deg(Rotation.from_matrix(rotation.T@t[:3,:3]).magnitude()))}
        event={"before":before,"after":after,"requested_xyz_absolute_m":target_xyz.tolist(),"errors":errors,
               "joint_command_rad":self.persistent.commanded_joints.tolist(),"executor":"continuous RightArmServo"}
        (self.folder/"latest_tracking.json").write_text(json.dumps(event,indent=2))
        if errors["position_m"] > .0015 or errors["z_m"] > .001 or errors["orientation_deg"] > .5:
            raise RuntimeError(f"Continuous servo tracking rejected: {errors}")
        return event

    def snapshot(self):
        if self.msg is None or time.monotonic()-self.received > .25:
            raise RuntimeError("Joint feedback missing or stale")
        stamp = self.msg.header.stamp.sec+self.msg.header.stamp.nanosec*1e-9
        if abs(self.get_clock().now().nanoseconds*1e-9-stamp) > .25:
            raise RuntimeError("Joint sensor timestamp stale")
        indices = [self.msg.name.index(n) for n in self.names]
        q = np.array([self.msg.position[i] for i in indices])
        if len(self.msg.velocity) != len(self.msg.name):
            raise RuntimeError("Joint velocity feedback unavailable")
        v = np.array([self.msg.velocity[i] for i in indices])
        if not np.isfinite(q).all() or not np.isfinite(v).all():
            raise RuntimeError("Nonfinite feedback")
        return {"q":q.tolist(), "velocity":v.tolist(), "tcp_matrix":self.kin.forward(q).tolist(),
                "ros_timestamp":stamp,"host_monotonic":time.monotonic()}

    def stable(self, timeout=10):
        deadline = time.monotonic()+timeout
        window = []
        waiting_for_first_fresh=True
        while time.monotonic() < deadline:
            self.spin(.01 if self.persistent is not None else .05)
            if self.msg is None:
                continue
            try:
                state = self.snapshot()
            except RuntimeError:
                if waiting_for_first_fresh and self.persistent is None:
                    continue
                raise
            waiting_for_first_fresh=False
            window.append(state)
            window = [s for s in window if state["host_monotonic"]-s["host_monotonic"] <= 1.2]
            if len(window) < 2 or window[-1]["host_monotonic"]-window[0]["host_monotonic"] < 1:
                continue
            # Motor velocity feedback has a nonzero quantization floor (~.037
            # rad/s at rest). Require stable measured positions as well.
            if max(abs(v) for s in window for v in s["velocity"]) > .06:
                continue
            if np.ptp(np.array([s["q"] for s in window]), axis=0).max() > .0015:
                continue
            xyz = np.array([np.array(s["tcp_matrix"])[:3,3] for s in window])
            if np.linalg.norm(np.ptp(xyz, axis=0)) > .00035:
                continue
            return state
        raise RuntimeError("Robot did not settle with fresh stable feedback")

    def await_future(self, future, timeout):
        deadline = time.monotonic()+timeout
        while not future.done() and time.monotonic() < deadline:
            self.spin(.01 if self.persistent is not None else .05)
            self.snapshot()
        if not future.done():
            raise TimeoutError("ROS request timed out")
        return future.result()

    def capture(self, label):
        before = self.stable()
        cmd = ["/home/yjd/miniforge3/envs/lerobot-py312/bin/python", "-I",
               str(ROOT/"scripts/capture_wrist_probe_frame.py"), "--output", str(self.folder/label),
               "--reference", str(ROOT/"logs/standard_top_down_20261016/repositioned_reference_02/reference.json")]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic()+60
        samples = []
        try:
            while process.poll() is None:
                if time.monotonic() > deadline:
                    raise TimeoutError("Camera/detector capture timed out")
                self.spin(.01 if self.persistent is not None else .05)
                state = self.snapshot()
                if not samples or state["host_monotonic"]-samples[-1]["host_monotonic"] >= .02:
                    samples.append(state)
                if np.linalg.norm(np.array(state["tcp_matrix"])[:3,3]-np.array(before["tcp_matrix"])[:3,3]) > .003:
                    raise RuntimeError("Unexpected robot displacement during camera request")
            stdout, stderr = process.communicate()
            if process.returncode != 0:
                raise RuntimeError(f"Capture failed: {stderr} {stdout}")
        finally:
            if process.poll() is None:
                process.terminate()
                process.communicate(timeout=5)
            trace={"before":before,"samples":samples}
            if self.persistent is not None:
                self.capture_feedback_traces[label]=trace
            else:
                (self.folder/f"{label}_feedback_trace.json").write_text(json.dumps(trace,indent=2))
        info = json.loads((self.folder/label/"capture.json").read_text())
        nearest = min(samples, key=lambda s:abs(s["host_monotonic"]-info["host_capture_monotonic"]))
        if abs(nearest["host_monotonic"]-info["host_capture_monotonic"]) > .15:
            raise RuntimeError("No joint feedback close to image capture")
        exposure_window=[s for s in samples if info["host_capture_monotonic"]-.6 <= s["host_monotonic"] <= info["host_capture_monotonic"]+.1]
        if len(exposure_window) < 5 or exposure_window[-1]["host_monotonic"]-exposure_window[0]["host_monotonic"] < .4:
            raise RuntimeError("Insufficient feedback window around exposure")
        q_range=np.ptp(np.array([s["q"] for s in exposure_window]),axis=0)
        xyz_range=np.ptp(np.array([np.array(s["tcp_matrix"])[:3,3] for s in exposure_window]),axis=0)
        if q_range.max() > .0015 or np.linalg.norm(xyz_range) > .00035:
            raise RuntimeError("Robot was not stable around image exposure")
        payload = {"image":info,"state":nearest,"state_before":before,"state_after":self.stable(),
                   "exposure_joint_range_rad":q_range.tolist(),"exposure_tcp_range_m":xyz_range.tolist(),
                   "source":"joint feedback FK; physical Cartesian accuracy not independently established"}
        (self.folder/label/"sample.json").write_text(json.dumps(payload, indent=2))
        return payload

    def feedback_move(self, target_xyz, rotation, minimum_run_sec=0.):
        raise RuntimeError("Physical probes suspended: stop/support handoff is not validated")
        from src.teleop.right_arm_servo import RightArmServo
        before = self.stable()
        q0 = np.array(before["q"])
        t0 = np.array(before["tcp_matrix"])
        if np.linalg.norm(target_xyz[:2]-t0[:2,3]) > .0035 or abs(target_xyz[2]-t0[2,3]) > .001:
            raise RuntimeError("Feedback servo goal exceeds local XY/Z allowance")
        if self.reference is None or time.monotonic()-self.reference_received > .25:
            raise RuntimeError("Fresh controller reference required")
        command_start = np.array(self.reference)
        if not np.isfinite(command_start).all() or np.max(abs(command_start-q0)) > .02:
            raise RuntimeError("Initial controller reference gap too large")
        config = dict(servo_linear_gain=2.,servo_angular_gain=2.,servo_max_linear_speed_mps=.001,
                      servo_max_angular_speed_radps=.02,servo_max_joint_speed_radps=.025,
                      servo_damping=.02,servo_position_tolerance_m=.0005,
                      servo_orientation_tolerance_rad=.0035,servo_minimum_singular_value=.0001,
                      servo_velocity_smoothing=.4,servo_update_period_sec=.05,
                      servo_command_horizon_sec=.15,servo_watchdog_stop_sec=.45,
                      joint_limit_margin_rad=.02,joint_delta_limit_rad=.025)
        servo = RightArmServo(self,config,self.kin)
        servo.active_controller = servo._find_active_controller()
        servo.publisher = servo.publishers[servo.active_controller]
        servo.commanded_joints = command_start.copy()
        servo.filtered_velocity = np.zeros(7)
        servo.active = True
        target = np.eye(4)
        target[:3,:3],target[:3,3] = rotation,target_xyz
        trace=[]
        last_safe=command_start.copy()
        converged_since=None
        started=time.monotonic()
        try:
            if not self.validity.wait_for_service(timeout_sec=3):
                raise RuntimeError("Collision checking unavailable")
            while time.monotonic()-started < 15:
                cycle=time.monotonic()
                rclpy.spin_once(self,timeout_sec=.01)
                state=self.snapshot()
                q=np.array(state["q"])
                actual=np.array(state["tcp_matrix"])
                pos=float(np.linalg.norm(actual[:3,3]-target_xyz))
                angle=float(np.rad2deg(Rotation.from_matrix(rotation.T@actual[:3,:3]).magnitude()))
                if np.linalg.norm(actual[:2,3]-t0[:2,3]) > .006 or abs(actual[2,3]-t0[2,3]) > .002 or angle > 1.:
                    raise RuntimeError("Actual feedback left local servo envelope")
                velocity=servo.policy.compute(q,target).joint_velocity
                filtered=.4*velocity+.6*servo.filtered_velocity
                first=servo.commanded_joints+filtered*.05
                stop=first+filtered*.15
                if np.max(abs(stop-command_start)) > .04 or np.max(abs(stop-q)) > .025:
                    raise RuntimeError("Feedback correction exhausted joint-command allowance")
                # Check the full commanded-reference interval before publishing.
                for ratio in (0.,.5,1.):
                    requested=last_safe+ratio*(stop-last_safe)
                    model=self.kin.forward(requested)
                    if not self.kin.within_limits(requested,.02) or np.linalg.norm(model[:3,3]-t0[:3,3]) > .015:
                        raise RuntimeError("Servo command outside local model/joint envelope")
                    req=GetStateValidity.Request()
                    req.group_name="right_arm"
                    req.robot_state.joint_state=copy.deepcopy(self.msg)
                    req.robot_state.is_diff=False
                    for n,value in zip(self.names,requested):
                        req.robot_state.joint_state.position[req.robot_state.joint_state.name.index(n)]=float(value)
                    if not self.await_future(self.validity.call_async(req),.5).valid:
                        raise RuntimeError("Feedback command collision")
                # RightArmServo integrates from its prior command target.
                servo.publish(q,target)
                last_safe=servo.commanded_joints.copy()
                trace.append({"elapsed":time.monotonic()-started,"state":state,
                              "command_rad":last_safe.tolist(),"position_error_m":pos,"orientation_error_deg":angle})
                if pos <= .0005 and angle <= .2:
                    if converged_since is None:converged_since=time.monotonic()
                    if time.monotonic()-converged_since >= .5 and time.monotonic()-started >= minimum_run_sec:break
                else:converged_since=None
                while time.monotonic()-cycle < .05:
                    rclpy.spin_once(self,timeout_sec=.005)
            else:
                raise RuntimeError("Feedback servo timed out before convergence")
        finally:
            # Freeze the last checked command, preserving loaded-joint support.
            servo._publish_hold(last_safe)
            servo.active=False
            (self.folder/"feedback_servo_trace.json").write_text(json.dumps(trace,indent=2))
        after=self.stable()
        t=np.array(after["tcp_matrix"])
        errors={"position_m":float(np.linalg.norm(t[:3,3]-target_xyz)),
                "z_m":float(abs(t[2,3]-target_xyz[2])),
                "orientation_deg":float(np.rad2deg(Rotation.from_matrix(rotation.T@t[:3,:3]).magnitude()))}
        event={"before":before,"after":after,"requested_xyz_absolute_m":target_xyz.tolist(),
               "errors":errors,"joint_command_rad":last_safe.tolist(),"executor":"existing RightArmServo feedback"}
        (self.folder/"latest_tracking.json").write_text(json.dumps(event,indent=2))
        if errors["position_m"] > .0015 or errors["z_m"] > .001 or errors["orientation_deg"] > .5:
            raise RuntimeError(f"Feedback-servo settled tracking failed: {errors}")
        return event

    def move(self, target_xyz, rotation):
        raise RuntimeError("Physical probes suspended: stop/support handoff is not validated")
        if self.discrete_feedback:
            return self.discrete_move(target_xyz, rotation)
        if self.persistent is not None:
            return self.persistent_move(target_xyz,rotation)
        if self.feedback_servo:
            return self.feedback_move(target_xyz,rotation)
        before = self.stable()
        q = np.asarray(before["q"])
        actual = np.asarray(before["tcp_matrix"])
        if np.linalg.norm(target_xyz[:2]-actual[:2,3]) > .0035 or abs(target_xyz[2]-actual[2,3]) > .001:
            raise RuntimeError("Requested origin-relative goal exceeds local XY step/Z allowance")
        predicted = solve_probe_ik(self.kin, q, target_xyz, rotation, self.hold_shoulder)
        command = predicted.copy()
        command_start = q.copy()
        if self.hold_shoulder:
            if self.reference is None or time.monotonic()-self.reference_received > .25:
                raise RuntimeError("No fresh controller reference to freeze shoulder")
            # Keep the existing motor target; IK uses actual shoulder angle.
            # Replacing this with actual q[0] would itself command shoulder motion.
            command[0] = command_start[0] = self.reference[0]
            if abs(command[0]-q[0]) > .01:
                raise RuntimeError("Existing shoulder tracking error too large to freeze")
        if not self.validity.wait_for_service(timeout_sec=3):
            raise RuntimeError("Collision checking unavailable")
        for ratio in np.linspace(0, 1, 21):
            req = GetStateValidity.Request()
            req.group_name = "right_arm"
            req.robot_state.joint_state = copy.deepcopy(self.msg)
            req.robot_state.is_diff = False
            for name, value in zip(self.names, q+ratio*(predicted-q)):
                req.robot_state.joint_state.position[req.robot_state.joint_state.name.index(name)] = float(value)
            if not self.await_future(self.validity.call_async(req), 3).valid:
                raise RuntimeError("Probe joint path collision")
        (self.folder/"latest_plan.json").write_text(json.dumps({"start":before,"goal_xyz_absolute_m":target_xyz.tolist(),
            "goal_joints_rad":command.tolist(),"predicted_actual_joints_rad":predicted.tolist(),
            "hold_shoulder":self.hold_shoulder,
            "command_semantics":"absolute joint trajectory; base XY goal relative to fixed episode origin; shoulder command frozen at existing reference when enabled"}, indent=2))
        if not self.action.wait_for_server(timeout_sec=3):
            raise RuntimeError("JTC action unavailable")
        # Recheck start immediately before sending; never execute a stale solution.
        rclpy.spin_once(self, timeout_sec=.05)
        if np.max(np.abs(np.array(self.snapshot()["q"])-q)) > .002:
            raise RuntimeError("Robot moved after planning")
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = self.names
        for seconds, positions in ((.2,command_start), (2.7,command), (4.7,command)):
            point = JointTrajectoryPoint()
            point.positions = positions.tolist()
            point.velocities = [0.]*7
            point.time_from_start = Duration(sec=int(seconds),nanosec=round((seconds-int(seconds))*1e9))
            goal.trajectory.points.append(point)
        goal.goal_time_tolerance = Duration(sec=6)
        goal.goal_tolerance = [JointTolerance(name=n,position=.01,velocity=.02) for n in self.names]
        self.response_trace_active=True
        handle = self.await_future(self.action.send_goal_async(goal), 3)
        if not handle.accepted:
            raise RuntimeError("Probe trajectory rejected")
        try:
            result = self.await_future(handle.get_result_async(), 13).result
            if result.error_code != 0:
                raise RuntimeError(f"JTC probe failed: {result.error_code} {result.error_string}")
        except BaseException:
            cancel = handle.cancel_goal_async()
            rclpy.spin_until_future_complete(self, cancel, timeout_sec=2)
            raise
        after = self.stable()
        t_actual = np.array(after["tcp_matrix"])
        errors = {"position_m":float(np.linalg.norm(t_actual[:3,3]-target_xyz)),
                  "z_m":float(abs(t_actual[2,3]-target_xyz[2])),
                  "orientation_deg":float(np.rad2deg(Rotation.from_matrix(rotation.T@t_actual[:3,:3]).magnitude()))}
        tracking = {"before":before,"after":after,"requested_xyz_absolute_m":target_xyz.tolist(),
                    "errors":errors,"joint_command_rad":command.tolist(),"predicted_actual_joints_rad":predicted.tolist(),
                    "hold_shoulder":self.hold_shoulder}
        (self.folder/"latest_tracking.json").write_text(json.dumps(tracking, indent=2))
        if self.hold_shoulder and abs(after["q"][0]-q[0]) > .001:
            raise RuntimeError("Shoulder moved despite frozen motor reference")
        if errors["position_m"] > .0015 or errors["z_m"] > .001 or errors["orientation_deg"] > .5:
            raise RuntimeError(f"Actual probe tracking out of bounds: {errors}")
        return tracking

    def discrete_move(self, target_xyz, rotation):
        raise RuntimeError("Physical probes suspended: stop/support handoff is not validated")
        before=self.stable()
        origin=np.array(before["tcp_matrix"])
        target=np.eye(4)
        target[:3,:3],target[:3,3]=rotation,target_xyz
        if np.linalg.norm(target_xyz[:2]-origin[:2,3]) > .0035 or abs(target_xyz[2]-origin[2,3]) > .001:
            raise RuntimeError("Discrete request exceeds local XY/Z allowance")
        if self.reference is None or time.monotonic()-self.reference_received > .25:
            raise RuntimeError("Fresh reference required for discrete support offset")
        budget=DiscreteStepBudget(self.reference)
        if max(abs(budget.command-before["q"])) > .01:
            raise RuntimeError("Discrete starting support offset too large")
        if not self.validity.wait_for_service(timeout_sec=3) or not self.action.wait_for_server(timeout_sec=3):
            raise RuntimeError("Discrete IK executor services unavailable")
        history=[]
        overall_deadline=time.monotonic()+60
        def checked_state():
            if time.monotonic() > overall_deadline:
                raise TimeoutError("Discrete overall motion/settling timeout")
            state=self.snapshot()
            pose=np.array(state["tcp_matrix"])
            angle=pose_errors(pose,origin)["orientation_deg"]
            if (np.linalg.norm(pose[:2,3]-origin[:2,3]) > .006 or
                abs(pose[2,3]-origin[2,3]) > .002 or angle > 1.):
                (self.folder/"discrete_guard_stop.json").write_text(json.dumps({
                    "state":state,"origin_matrix":origin.tolist(),
                    "actual_minus_origin_xyz_m":(pose[:3,3]-origin[:3,3]).tolist(),
                    "orientation_from_origin_deg":angle,
                    "command_rad":budget.command.tolist()},indent=2))
                raise RuntimeError("Discrete actual pose left local envelope")
            if self.reference is None or time.monotonic()-self.reference_received > .25:
                raise RuntimeError("Discrete controller reference stale")
            if max(abs(budget.command-state["q"])) > .02:
                raise RuntimeError("Discrete actual/command joint gap exceeded")
            return state
        try:
            for attempt in range(3):
                state=checked_state()
                q=np.array(state["q"])
                solved=solve_probe_ik(self.kin,q,target_xyz,rotation)
                command=budget.propose(q,solved)
                # Check both predicted actual motion and the support-offset command path.
                for start,end in ((q,solved),(budget.command,command)):
                    for ratio in np.linspace(0,1,21):
                        values=start+ratio*(end-start)
                        if (not self.kin.within_limits(values,.02) or
                            np.linalg.norm(self.kin.forward(values)[:3,3]-origin[:3,3]) > .015):
                            raise RuntimeError("Discrete command outside model envelope")
                        req=GetStateValidity.Request()
                        req.group_name="right_arm"
                        req.robot_state.joint_state=copy.deepcopy(self.msg)
                        for name,value in zip(self.names,values):
                            req.robot_state.joint_state.position[req.robot_state.joint_state.name.index(name)]=float(value)
                        if not self.await_future(self.validity.call_async(req),3).valid:
                            raise RuntimeError("Discrete correction collision")
                if max(abs(np.array(checked_state()["q"])-q)) > .0015:
                    raise RuntimeError("Discrete seed changed during planning")
                goal=FollowJointTrajectory.Goal()
                goal.trajectory.joint_names=self.names
                for seconds,values in ((.2,budget.command),(2.7,command),(4.7,command)):
                    point=JointTrajectoryPoint()
                    point.positions=values.tolist()
                    point.velocities=[0.]*7
                    point.time_from_start=Duration(sec=int(seconds),nanosec=round((seconds-int(seconds))*1e9))
                    goal.trajectory.points.append(point)
                goal.goal_time_tolerance=Duration(sec=6)
                goal.goal_tolerance=[JointTolerance(name=n,position=.01,velocity=.02) for n in self.names]
                event={"attempt":attempt,"before":state,"command_start_rad":budget.command.tolist(),
                       "joint_command_rad":command.tolist(),"predicted_actual_joints_rad":solved.tolist()}
                history.append(event)
                (self.folder/"discrete_tracking.json").write_text(json.dumps(history,indent=2))
                self.response_trace_active=True
                handle=self.await_future(self.action.send_goal_async(goal),3)
                if not handle.accepted:
                    raise RuntimeError("Discrete trajectory rejected")
                budget.commit(command)
                try:
                    future=handle.get_result_async()
                    deadline=time.monotonic()+13
                    while not future.done():
                        rclpy.spin_once(self,timeout_sec=.02)
                        checked_state()
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Discrete action timeout")
                    if future.result().result.error_code != 0:
                        raise RuntimeError("Discrete trajectory controller failure")
                except BaseException:
                    self.await_future(handle.cancel_goal_async(),2)
                    raise
                monitor=PoseSettlingMonitor(target)
                deadline=time.monotonic()+10
                settled=False
                while time.monotonic()<deadline:
                    rclpy.spin_once(self,timeout_sec=.02)
                    after=checked_state()
                    if monitor.update(after):
                        settled=True
                        break
                event.update(after=after,errors=pose_errors(after["tcp_matrix"],target),settled=settled)
                if settled:
                    return {"before":before,"after":after,"errors":event["errors"],
                            "requested_xyz_absolute_m":target_xyz.tolist(),
                            "joint_command_rad":command.tolist(),"executor":"bounded discrete feedback"}
                # Only a stable, improving response can justify another bounded correction.
                stable=self.stable(timeout=3)
                checked_state()
                if error_score(pose_errors(stable["tcp_matrix"],target)) <= 1:
                    raise RuntimeError("Discrete target in tolerance but continuous settling unverified; no correction")
                DiscreteStepBudget.require_progress(q,np.array(stable["q"]),
                    error_score(pose_errors(state["tcp_matrix"],target)),
                    error_score(pose_errors(stable["tcp_matrix"],target)))
            raise RuntimeError("Discrete correction count exhausted before arrival")
        finally:
            (self.folder/"discrete_tracking.json").write_text(json.dumps(history,indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--max-moves", type=int, default=1)
    parser.add_argument("--hold-shoulder", action="store_true")
    parser.add_argument("--feedback-servo", action="store_true")
    parser.add_argument("--continuous-hold", action="store_true")
    parser.add_argument("--discrete-feedback", action="store_true",
                        help="Bounded complete trajectories with actual-pose settling and finite corrections")
    parser.add_argument("--interactive-hold", action="store_true",
                        help="Maintain feedback between stages; n continues, q stops")
    args = parser.parse_args()
    if args.execute or args.continuous_hold or args.feedback_servo:
        parser.error("Physical probes suspended pending validated stop/support handoff; baseline capture only")
    if not 0 <= args.max_moves <= 8:
        parser.error("max-moves must be 0..8")
    if sum((args.hold_shoulder,args.feedback_servo,args.continuous_hold,args.discrete_feedback)) > 1:
        parser.error("Choose one probe execution strategy")
    if args.interactive_hold and not args.continuous_hold:
        parser.error("interactive-hold requires continuous-hold")
    args.session.mkdir(parents=True, exist_ok=True)
    with (args.session/"probe.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rclpy.init()
        node = Probe(args.session, args.hold_shoulder, args.feedback_servo,args.discrete_feedback)
        path = args.session/"probe.json"
        data = json.loads(path.read_text()) if path.exists() else {"stage":"baseline", "samples":[], "moves":[],"status":"incomplete"}
        try:
            if data.get("hold_shoulder", args.hold_shoulder) != args.hold_shoulder:
                raise RuntimeError("Cannot change shoulder strategy within a probe episode")
            data["hold_shoulder"] = args.hold_shoulder
            if data.get("discrete_feedback",args.discrete_feedback) != args.discrete_feedback:
                raise RuntimeError("Cannot change discrete executor within a session")
            data["discrete_feedback"]=args.discrete_feedback
            if data.get("feedback_servo",args.feedback_servo) != args.feedback_servo:
                raise RuntimeError("Cannot change executor within a probe episode")
            data["feedback_servo"]=args.feedback_servo
            if data.get("continuous_hold",args.continuous_hold) != args.continuous_hold:
                raise RuntimeError("Cannot change continuous-hold strategy within a session")
            data["continuous_hold"]=args.continuous_hold
            if data.get("status") == "stopped" or data.get("pending_move") or data.get("pending_capture"):
                raise RuntimeError("Interrupted/failed probe session requires review before resuming")
            if not data["samples"]:
                state = node.stable()
                t = np.array(state["tcp_matrix"])
                old = json.loads((ROOT/"logs/standard_top_down_20261016/repositioned_reference_02/point_000_observation.json").read_text())
                reference_pose = np.array(old["modeled_tcp"]["matrix"])
                if np.linalg.norm(t[:3,3]-reference_pose[:3,3]) > .01 or Rotation.from_matrix(reference_pose[:3,:3].T@t[:3,:3]).magnitude() > np.deg2rad(2):
                    raise RuntimeError("Robot is not at the verified observation pose")
                if args.continuous_hold:
                    node.start_persistent()
                    # Establish the hold before exposing the baseline frame.
                    deadline=time.monotonic()+5
                    while time.monotonic()<deadline:node.spin(.01)
                data["samples"].append(node.capture("baseline"))
                data["origin_matrix"] = data["samples"][0]["state"]["tcp_matrix"]
            else:
                state = node.stable()
                previous = data["samples"][-1]["state_after"]
                if np.max(np.abs(np.array(state["q"])-previous["q"])) > .003:
                    raise RuntimeError("Resume state differs from previous captured endpoint")
                if args.continuous_hold:
                    node.start_persistent()
            origin = np.array(data["origin_matrix"])
            schedule = [("x_plus",[.002,0]),("x_return",[0,0]),("x_minus",[-.002,0]),("x_return2",[0,0]),
                        ("y_plus",[0,.002]),("y_return",[0,0]),("y_minus",[0,-.002]),("y_return2",[0,0])]
            if not args.execute:
                print("BASELINE_ONLY: no motion requested", flush=True)
                return
            for _ in range(args.max_moves):
                index = len(data["moves"])
                if index >= len(schedule):
                    break
                label, offset = schedule[index]
                print(f"PROBE {index+1}/8 {label}: fixed-origin base XY {offset} m", flush=True)
                target = origin[:3,3].copy()
                target[:2] += offset
                data["pending_move"] = label
                path.write_text(json.dumps(data, indent=2))
                event = node.move(target, origin[:3,:3])
                data["pending_capture"] = label
                data["moves"].append(event)
                path.write_text(json.dumps(data, indent=2))
                sample = node.capture(label)
                captured_pose=np.array(sample["state"]["tcp_matrix"])
                capture_errors={"position_m":float(np.linalg.norm(captured_pose[:3,3]-target)),
                                "z_m":float(abs(captured_pose[2,3]-target[2])),
                                "orientation_deg":float(np.rad2deg(Rotation.from_matrix(origin[:3,:3].T@captured_pose[:3,:3]).magnitude()))}
                sample["tracking_at_capture"]=capture_errors
                if capture_errors["position_m"] > .0015 or capture_errors["z_m"] > .001 or capture_errors["orientation_deg"] > .5:
                    raise RuntimeError(f"Robot drifted off probe target before exposure: {capture_errors}")
                data["samples"].append(sample)
                data.pop("pending_move",None)
                data.pop("pending_capture",None)
                print(f"CAPTURED {label}: {sample['image']['center_px']}, feedback {event['errors']}", flush=True)
                path.write_text(json.dumps(data,indent=2))
                if args.interactive_hold and len(data["moves"]) < 8:
                    print("HOLDING_TCP: n + Enter for next stage; q + Enter to stop",flush=True)
                    deadline=time.monotonic()+120
                    while time.monotonic()<deadline:
                        node.spin(.01)
                        if select.select([sys.stdin],[],[],0)[0]:
                            command=sys.stdin.readline().strip().lower()
                            if command=="n":break
                            if command in ("q",""):
                                data["status"]="operator_stopped_between_stages"
                                return
                    else:
                        raise TimeoutError("Between-stage feedback hold timed out")
            data["status"] = "complete" if len(data["moves"]) == 8 else "awaiting_next_staged_probe"
        except BaseException as exc:
            data["status"] = "stopped"
            data["stop_reason"] = str(exc)
            raise
        finally:
            node.response_trace_active=False
            if node.jtc_response_trace:
                (args.session/"jtc_response_trace.json").write_text(json.dumps(node.jtc_response_trace,indent=2))
            path.write_text(json.dumps(data, indent=2))
            if args.continuous_hold:
                node.stop_persistent()
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
