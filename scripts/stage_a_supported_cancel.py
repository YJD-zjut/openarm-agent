#!/usr/bin/env python3
"""One reviewed supported-cancel experiment; defaults to read-only preflight."""
import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from alignment.supported_cancel import (
    constant_reference_goal, review_supported_start, run_supported_cancel,
)
from controllers.serial_chain_kinematics import SerialChainKinematics

NAMES = [f"openarm_right_joint{i}" for i in range(1,8)]
ACTION = "/right_joint_trajectory_controller/follow_joint_trajectory"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reviewed-state",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True,help="New JSONL evidence file")
    p.add_argument("--replay",type=Path,help="Offline preflight only, never creates ROS entities")
    p.add_argument("--execute-supported-cancel",action="store_true")
    p.add_argument("--support-confirmed",action="store_true")
    args = p.parse_args()
    if args.output.exists(): p.error("Output must be new")
    if args.execute_supported_cancel and (args.replay or not args.support_confirmed):
        p.error("Execution requires confirmed support and live feedback, not replay")
    reviewed = json.loads(args.reviewed_state.read_text())["samples"][-1]
    kin = SerialChainKinematics.from_urdf_file(
        ROOT/"generated/v10_bimanual_stock_d435_gravity_candidate.urdf","right")
    with args.output.open("x") as stream:
        def log(event):
            stream.write(json.dumps({"host_monotonic":time.monotonic(),**event},allow_nan=False)+"\n")
            stream.flush()
        if args.replay:
            samples = json.loads(args.replay.read_text())["samples"]
            # A replay cannot establish current control ownership.
            result = review_supported_start(samples,kin.forward,reviewed_sample=reviewed,
                topic_publishers=None,action_clients=["unverified_in_offline_replay"],
                support_confirmed=args.support_confirmed)
            log({"event":"offline_preflight","review":result,"motion_sent":False})
            print(json.dumps(result,indent=2))
            return 0 if result["eligible"] else 2

        import rclpy
        from rclpy.node import Node
        from rclpy.action import ActionClient
        from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy
        from control_msgs.action import FollowJointTrajectory
        from control_msgs.msg import JointTrajectoryControllerState,DynamicJointState
        from sensor_msgs.msg import JointState
        from action_msgs.msg import GoalStatusArray
        from controller_manager_msgs.srv import ListControllers
        from alignment.jtc_exit_transport import JtcExitTransport

        rclpy.init()
        node = Node("stage_a_supported_cancel")
        latest,active,anchor = {},set(),{}
        def stamp(msg): return msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        def actual(msg):
            if all(n in msg.name for n in NAMES):
                latest["q"] = [float(msg.position[msg.name.index(n)]) for n in NAMES]
                latest["actual_stamp"],latest["actual_received"] = stamp(msg),time.monotonic()
                log({"event":"actual_raw","source_stamp":stamp(msg),"q":latest["q"]})
                if anchor:
                    q = np.array(latest["q"])
                    if not np.isfinite(q).all() or np.max(abs(q-anchor["q"]))>.0008:
                        anchor["violation"] = "Joint cancellation transient exceeded bounds"
                    elif np.linalg.norm(kin.forward(q)[:3,3]-anchor["xyz"])>.00035:
                        anchor["violation"] = "TCP cancellation transient exceeded bounds"
        def reference(msg):
            if all(n in msg.joint_names for n in NAMES):
                latest["reference"] = [float(msg.reference.positions[msg.joint_names.index(n)]) for n in NAMES]
                latest["reference_stamp"],latest["reference_received"] = stamp(msg),time.monotonic()
                log({"event":"reference_raw","source_stamp":stamp(msg),"reference":latest["reference"]})
        def dynamic(msg):
            latest["dynamic"] = {n:dict(zip(v.interface_names,v.values))
                for n,v in zip(msg.joint_names,msg.interface_values) if n in NAMES}
            latest["dynamic_stamp"],latest["dynamic_received"] = stamp(msg),time.monotonic()
            log({"event":"compensation_raw","source_stamp":stamp(msg),"dynamic":latest["dynamic"]})
        def status(msg):
            active.clear()
            active.update(bytes(s.goal_info.goal_id.uuid) for s in msg.status_list if s.status in (1,2,3))
        qos = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,
                         reliability=ReliabilityPolicy.RELIABLE)
        subscriptions = [
            node.create_subscription(JointState,"/joint_states",actual,10),
            node.create_subscription(JointTrajectoryControllerState,
                "/right_joint_trajectory_controller/controller_state",reference,10),
            node.create_subscription(DynamicJointState,"/dynamic_joint_states",dynamic,10),
            node.create_subscription(GoalStatusArray,ACTION+"/_action/status",status,qos)]
        def spin(seconds): rclpy.spin_once(node,timeout_sec=seconds)
        def snapshot():
            if anchor.get("violation"): raise RuntimeError(anchor["violation"])
            now,ros = time.monotonic(),node.get_clock().now().nanoseconds/1e9
            for field in ("actual","reference","dynamic"):
                ages = [now-latest[field+"_received"],ros-latest[field+"_stamp"]]
                if not np.isfinite(ages).all() or min(ages)<0 or max(ages)>.25:
                    raise RuntimeError(field+" feedback stale")
            q,ref = latest["q"],latest["reference"]
            if not np.isfinite(q+ref).all(): raise RuntimeError("Nonfinite feedback")
            xyz = kin.forward(q)[:3,3]
            if anchor:
                if np.max(abs(np.array(q)-anchor["q"]))>.0008 or np.linalg.norm(xyz-anchor["xyz"])>.00035:
                    raise RuntimeError("Cancellation transition/drift exceeded bounds")
            return dict(q=list(q),reference=list(ref),tcp_xyz_m=xyz.tolist(),
                actual_source_stamp_sec=latest["actual_stamp"],
                reference_source_stamp_sec=latest["reference_stamp"],
                actual_age_sec=now-latest["actual_received"],
                reference_age_sec=now-latest["reference_received"],
                actual_source_age_sec=ros-latest["actual_stamp"],
                reference_source_age_sec=ros-latest["reference_stamp"],
                dynamic_age_sec=now-latest["dynamic_received"],
                dynamic_source_age_sec=ros-latest["dynamic_stamp"],
                dynamic=latest["dynamic"],ros_timestamp=latest["actual_stamp"])
        def sample():
            state = snapshot()
            log({"event":"feedback",**state})
            return dict(actual_rad=state["q"],reference_rad=state["reference"],
                host_monotonic=time.monotonic(),**{k:v for k,v in state.items()
                    if k not in ("q","reference")})
        def ownership():
            clients=[]
            for name,ns in node.get_node_names_and_namespaces():
                if name == node.get_name() and ns == node.get_namespace(): continue
                if any(s==ACTION+"/_action/send_goal" for s,t in node.get_client_names_and_types_by_node(name,ns)):
                    clients.append(ns.rstrip("/")+"/"+name)
            return len(node.get_publishers_info_by_topic(
                "/right_joint_trajectory_controller/joint_trajectory")),clients
        try:
            deadline = time.monotonic()+5
            while not all(k in latest for k in ("q","reference","dynamic")):
                if time.monotonic()>deadline: raise TimeoutError("Missing feedback")
                spin(.02)
            baseline,end = [],time.monotonic()+11
            last_stamp = None
            while time.monotonic()<end:
                spin(.02)
                if latest["actual_stamp"] != last_stamp:
                    baseline.append(sample()); last_stamp=latest["actual_stamp"]
            pubs,clients = ownership()
            result = review_supported_start(baseline,kin.forward,reviewed_sample=reviewed,
                topic_publishers=pubs,action_clients=clients,support_confirmed=args.support_confirmed)
            if active: result["eligible"]=False; result["reasons"].append("another goal active")
            log({"event":"preflight","review":result})
            if not args.execute_supported_cancel or not result["eligible"]:
                print(json.dumps(result,indent=2)); return 0 if result["eligible"] else 2

            class Experiment(JtcExitTransport):
                def send_constant(self,timeout):
                    deadline = time.monotonic()+.25
                    while latest["actual_stamp"] == baseline[-1]["ros_timestamp"]:
                        if time.monotonic()>=deadline: raise TimeoutError("No fresh final sample")
                        spin(.01)
                    state = sample()
                    pubs,clients = ownership()
                    final = review_supported_start([*baseline,state],kin.forward,
                        reviewed_sample=reviewed,topic_publishers=pubs,action_clients=clients,
                        support_confirmed=True)
                    log({"event":"final_preflight","review":final,"observed_active_goals":len(active)})
                    if not final["eligible"] or active: raise RuntimeError("Final preflight changed")
                    self.client = ActionClient(node,FollowJointTrajectory,ACTION)
                    if not self.client.wait_for_server(timeout_sec=1.): raise RuntimeError("JTC unavailable")
                    spin(0.)
                    immediate = snapshot()
                    if (np.max(abs(np.array(immediate["q"])-state["actual_rad"]))>.0008 or
                        np.max(abs(np.array(immediate["reference"])-state["reference_rad"]))>1e-6):
                        raise RuntimeError("State changed during server discovery")
                    anchor.update(q=np.array(immediate["q"]),xyz=np.array(immediate["tcp_xyz_m"]))
                    log({"event":"pre_send_anchor","actual_rad":anchor["q"].tolist(),
                         "tcp_xyz_m":anchor["xyz"].tolist()})
                    goal = constant_reference_goal(NAMES,state["reference_rad"])
                    log({"event":"send_requested","absolute_reference_rad":state["reference_rad"]})
                    self.handle = self._wait(self.client.send_goal_async(goal),timeout)
                    if not self.handle.accepted: raise RuntimeError("Constant goal rejected")
                    log({"event":"owned_goal","uuid":[int(x) for x in self.handle.goal_id.uuid]})
                def observe_active(self,seconds):
                    until=time.monotonic()+seconds
                    while time.monotonic()<until:
                        spin(.02); current=sample()
                        if np.max(abs(np.array(current["reference_rad"])-baseline[-1]["reference_rad"]))>1e-6:
                            raise RuntimeError("Constant reference changed unexpectedly")
                def fresh_actual(self,max_age,timeout):
                    q = super().fresh_actual(max_age,timeout)
                    log({"event":"pre_cancel_anchor","actual_rad":q.tolist(),
                         "tcp_xyz_m":kin.forward(q)[:3,3].tolist()})
                    return q

            controller_client = node.create_client(ListControllers,"/controller_manager/list_controllers")
            experiment = Experiment(handle=None,client=None,names=NAMES,snapshot=snapshot,
                spin=spin,log=log,alert=lambda message:print("SUPPORT REQUIRED: "+message,flush=True),
                authorized=True)
            if not controller_client.wait_for_service(timeout_sec=2.): raise RuntimeError("Controller manager unavailable")
            listing = experiment._wait(controller_client.call_async(ListControllers.Request()),2.)
            if not any(c.name=="right_joint_trajectory_controller" and c.state=="active" for c in listing.controller):
                raise RuntimeError("Right JTC not active")
            result = run_supported_cancel(experiment,authorized=True)
            log({"event":"experiment_result",**result})
            print(json.dumps(result,indent=2))
            return 0 if result["outcome"].startswith("supported_cancel_observed") else 3
        except BaseException as exc:
            log({"event":"unresolved_fault","error":str(exc),"motion_stopped":False})
            raise
        finally:
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__": sys.exit(main())
