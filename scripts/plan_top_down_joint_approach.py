#!/usr/bin/env python3
"""Collision-aware MoveIt plan-only request to a reviewed air-preview joint pose."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from sensor_msgs.msg import JointState
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, DisplayTrajectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))


def wait(node,future,timeout):
    deadline=time.monotonic()+timeout
    while not future.done() and time.monotonic()<deadline:
        rclpy.spin_once(node,timeout_sec=.1)
    if not future.done():raise TimeoutError('MoveIt planning request timed out; no execution requested')
    return future.result()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preview',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('Choose a new plan filename')
    data=json.loads(args.preview.read_text())
    if data.get('artifact_type')!='kinematic_air_preview_NOT_EXECUTABLE':parser.error('Wrong preview artifact')
    segment=next(s for s in data['segments'] if s['name'] in ('observation','observation_air'))
    endpoint=segment['points'][-1];names=data['joint_names'];target=endpoint['positions_rad']
    rclpy.init();node=Node('top_down_joint_approach_plan_only');latest=[]
    sub=node.create_subscription(JointState,'/joint_states',lambda msg:latest.append(msg),10)
    try:
        deadline=time.monotonic()+5
        while not latest and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
        if not latest:raise RuntimeError('No current actual joint state')
        msg=latest[-1]
        if not all(n in msg.name for n in names):raise RuntimeError('Incomplete right joint state')
        if abs((node.get_clock().now().nanoseconds/1e9)-(msg.header.stamp.sec+msg.header.stamp.nanosec/1e9))>.5:
            raise RuntimeError('Stale actual joint state')
        from controllers.serial_chain_kinematics import SerialChainKinematics
        kin=SerialChainKinematics.from_urdf_file(data['model_path'],'right')
        bounds={n:[float(lo+.05),float(hi-.05)] for n,lo,hi in zip(names,kin.lower_bounds,kin.upper_bounds)}
        if any(not bounds[n][0]<=q<=bounds[n][1] for n,q in zip(names,target)):
            raise ValueError('Observation target lacks 0.05 rad goal margin')
        client=ActionClient(node,MoveGroup,'/move_action')
        if not client.wait_for_server(timeout_sec=10):raise RuntimeError('MoveIt unavailable')
        goal=MoveGroup.Goal();goal.planning_options.plan_only=True
        goal.request.group_name='right_arm';goal.request.start_state.joint_state=msg
        goal.request.start_state.is_diff=False;goal.request.num_planning_attempts=10
        goal.request.allowed_planning_time=10.;goal.request.max_velocity_scaling_factor=.10
        goal.request.max_acceleration_scaling_factor=.08
        constraints=Constraints();constraints.name='top_down_observation_joint_posture'
        for n,q in zip(names,target):
            c=JointConstraint();c.joint_name=n;c.position=q;c.tolerance_above=.003;c.tolerance_below=.003;c.weight=1.
            constraints.joint_constraints.append(c)
        goal.request.goal_constraints=[constraints]
        handle=wait(node,client.send_goal_async(goal),15)
        if not handle.accepted:raise RuntimeError('Planning request rejected')
        response=wait(node,handle.get_result_async(),25);result=response.result
        if result.error_code.val!=1:raise RuntimeError(f'MoveIt planning failed: {result.error_code.val}')
        jt=result.planned_trajectory.joint_trajectory
        if list(jt.joint_names)!=names or len(jt.points)<2:raise RuntimeError('Invalid returned trajectory')
        points=[{'positions_rad':list(p.positions),'time_from_start_sec':p.time_from_start.sec+p.time_from_start.nanosec/1e9} for p in jt.points]
        from controllers.arrival_check import validate_goal_margin_path
        validate_goal_margin_path(names,points,bounds)
        if any(max(abs(a-b) for a,b in zip(p['positions_rad'],q['positions_rad']))>.18 for p,q in zip(points,points[1:])):
            raise RuntimeError('MoveIt sample spacing too large for saved-plan executor; review before resampling')
        plan={'arm_side':'right','plan_only':True,'joint_names':names,'target_link':data['tcp_link'] if 'tcp_link' in data else 'openarm_right_hand_tcp',
              'joint_goal_bounds_rad':bounds,'points':points,'target_xyz_m':[row[3] for row in endpoint['tcp_matrix'][:3]],
              'source_preview':str(args.preview),'moveit_scene_path_check':True,
              'physical_tool_environment_verified':False,'physical_execution_started':False}
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x') as f:json.dump(plan,f,indent=2)
        pub=node.create_publisher(DisplayTrajectory,'/display_planned_path',10)
        display=DisplayTrajectory();display.trajectory_start=result.trajectory_start;display.trajectory=[result.planned_trajectory]
        for _ in range(5):pub.publish(display);rclpy.spin_once(node,timeout_sec=.1)
        print(f'PLAN_ONLY_OK: {len(points)} points, {points[-1]["time_from_start_sec"]:.2f}s -> {args.output}')
    finally:
        node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
