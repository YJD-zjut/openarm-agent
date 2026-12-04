"""Unregistered ROS JTC exit adapter. Construction creates no ROS entities.

All I/O needs an explicitly supplied goal handle, client and feedback reader.
Authorization is false by default. The dedicated supported-cancel CLI binds
this only with its explicit execution flag; existing probes remain blocked.
"""
import time

import numpy as np
from action_msgs.msg import GoalStatus
from control_msgs.action import FollowJointTrajectory
from control_msgs.msg import JointTolerance
from trajectory_msgs.msg import JointTrajectoryPoint

from .jtc_probe_plan import ResidualDriftMonitor
from .probe_contract import joints


class JtcExitTransport:
    def __init__(self, *, handle, client, names, snapshot, spin,
                 log, alert, authorized=False, clock=time.monotonic):
        if len(names) != 7 or len(set(names)) != 7:
            raise ValueError("Seven unique joint names required")
        self.handle,self.client,self.names = handle,client,list(names)
        self.snapshot,self.spin,self.log,self.alert = snapshot,spin,log,alert
        self.authorized,self.clock = authorized,clock
        self.result = None
        self.replacement = False

    def _permit(self):
        if not self.authorized:
            raise RuntimeError("JTC exit adapter not authorized for physical I/O")

    def _wait(self,future,timeout):
        if not np.isfinite(timeout) or timeout <= 0:
            raise ValueError("Positive finite operation timeout required")
        deadline = self.clock()+timeout
        while not future.done():
            if self.clock() >= deadline:
                raise TimeoutError("JTC operation timeout; outcome may be unknown")
            self.spin(.02)
        return future.result()

    def status(self,timeout):
        self._permit()
        status = self.handle.status
        return {GoalStatus.STATUS_ACCEPTED:"active",GoalStatus.STATUS_EXECUTING:"active",
                GoalStatus.STATUS_CANCELING:"active",GoalStatus.STATUS_SUCCEEDED:"succeeded",
                GoalStatus.STATUS_CANCELED:"canceled",GoalStatus.STATUS_ABORTED:"aborted"}.get(status,"unknown")

    def cancel(self,timeout):
        self._permit()
        reply = self._wait(self.handle.cancel_goal_async(),timeout)
        own = bytes(self.handle.goal_id.uuid)
        matched = any(bytes(info.goal_id.uuid) == own for info in reply.goals_canceling)
        self.log({"event":"cancel_reply","return_code":reply.return_code,
                  "owned_uuid":list(own),"owned_goal_canceling":matched})
        if reply.goals_canceling and not matched:
            raise RuntimeError("Cancel reply contains another goal UUID; owned goal stop unconfirmed")
        # Empty canceling list can mean completion won the race. Caller must
        # inspect the terminal result rather than equating reply with stop.

    def wait_terminal(self,timeout):
        self._permit()
        if self.result is None:
            self.result = self.handle.get_result_async()
        reply = self._wait(self.result,timeout)
        self.log({"event":"terminal","status":reply.status,
                  "error_code":reply.result.error_code,
                  "error_string":reply.result.error_string})
        if reply.status == GoalStatus.STATUS_SUCCEEDED and reply.result.error_code != 0:
            raise RuntimeError("Inconsistent successful action/result error code")
        return {GoalStatus.STATUS_SUCCEEDED:"succeeded",GoalStatus.STATUS_CANCELED:"canceled",
                GoalStatus.STATUS_ABORTED:"aborted"}.get(reply.status,"unknown")

    def _fresh(self,max_age):
        state = self.snapshot()
        ages = [state["actual_age_sec"],state["reference_age_sec"],
                state["actual_source_age_sec"],state["reference_source_age_sec"]]
        if not np.isfinite(ages).all() or min(ages) < 0 or max(ages) > max_age:
            raise RuntimeError("Actual/reference feedback stale or invalid")
        joints(state["q"])
        joints(state["reference"])
        stamps = [state["actual_source_stamp_sec"],state["reference_source_stamp_sec"]]
        if not np.isfinite(stamps).all() or min(stamps) < 0:
            raise RuntimeError("Invalid source feedback timestamp")
        return state

    def fresh_actual(self,max_age,timeout):
        self._permit()
        self.spin(0.)
        return joints(self._fresh(max_age)["q"])

    def replace_hold(self,actual,timeout):
        self._permit()
        actual = joints(actual)
        fresh = self._fresh(.25)
        if max(abs(actual-joints(fresh["q"]))) > .0008:
            raise RuntimeError("Actual changed before hold replacement")
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = self.names
        for sec,nsec in ((0,200000000),(1,200000000)):
            p = JointTrajectoryPoint()
            p.positions,p.velocities = actual.tolist(),[0.]*7
            p.time_from_start.sec,p.time_from_start.nanosec = sec,nsec
            goal.trajectory.points.append(p)
        goal.goal_time_tolerance.sec = 2
        goal.goal_tolerance = [JointTolerance(name=n,position=.001) for n in self.names]
        new = self._wait(self.client.send_goal_async(goal),timeout)
        if not new.accepted:
            raise RuntimeError("Measured hold rejected")
        self.handle,self.result = new,None
        self.replacement = True
        self.log({"event":"hold_accepted","uuid":list(new.goal_id.uuid),
                  "absolute_joints_rad":actual.tolist()})

    def verify_hold(self,actual,duration,timeout):
        self._permit()
        if not np.isfinite(timeout) or timeout <= duration:
            raise ValueError("Hold timeout must exceed the observation duration")
        monitor = ResidualDriftMonitor(duration=duration)
        deadline = self.clock()+timeout
        actual = joints(actual)
        previous_reference_stamp = None
        source_progress = {}
        while self.clock() < deadline:
            self.spin(.02)
            state = self._fresh(.25)
            self.log({"event":"hold_feedback",**state})
            if (max(abs(joints(state["reference"])-actual)) > .001 or
                    max(abs(joints(state["q"])-actual)) > .001):
                raise RuntimeError("Hold reference/actual mismatch")
            reference_stamp = state["reference_source_stamp_sec"]
            if previous_reference_stamp is not None and reference_stamp < previous_reference_stamp:
                raise RuntimeError("Controller source timestamp moved backwards")
            previous_reference_stamp = reference_stamp
            for field in ("actual_source_stamp_sec","reference_source_stamp_sec"):
                stamp = state[field]
                previous,changed_at = source_progress.get(field,(stamp,self.clock()))
                if stamp != previous:
                    changed_at = self.clock()
                elif self.clock()-changed_at > .25:
                    raise RuntimeError("Source feedback stopped advancing: "+field)
                source_progress[field] = (stamp,changed_at)
            # Only actual feedback time can advance the drift dwell. A caller's
            # current ROS clock must not turn a cached sample into ten seconds
            # of independently observed stationary feedback.
            stable = monitor.update(state["actual_source_stamp_sec"],state["q"],state["tcp_xyz_m"])
            if self.replacement and self.status(0.) in ("aborted","canceled","unknown"):
                raise RuntimeError("Hold goal status invalid")
            if stable:
                if self.replacement and self.wait_terminal(min(1.,max(.01,deadline-self.clock()))) != "succeeded":
                    raise RuntimeError("Replacement hold did not complete successfully")
                return True
        raise TimeoutError("Hold dwell timeout")

    def operator_fault(self,reason):
        try:
            self.log({"event":"operator_support_required","reason":reason})
        finally:
            self.alert(reason)
