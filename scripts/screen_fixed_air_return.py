#!/usr/bin/env python3
"""Screen reverse of the one executed X+20 reference path; no motion output."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import PyKDL as kdl
import rclpy
from moveit_msgs.srv import GetStateValidity
from sensor_msgs.msg import JointState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
from screen_fixed_baseline_reentry import capture

SOURCE = ROOT / 'logs/fixed_air_x20_plan_20261102_v2.json'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--source-plan', type=Path, default=SOURCE)
    p.add_argument('--forward-execution', type=Path, default=ROOT / 'logs/fixed_air_x20_execution_20261102_01.json')
    args = p.parse_args()
    source_path = args.source_plan.resolve()
    source_bytes = source_path.read_bytes()
    source = json.loads(source_bytes)
    execution = json.loads(args.forward_execution.read_text())
    if not execution['completed'] or execution['fault'] is not None or source['requested_reference_dx_mm'] not in (10, 20):
        raise RuntimeError('Forward experiment evidence not suitable for a return screen')
    if args.source_plan != SOURCE and Path(execution['screen_path']).resolve() != source_path:
        raise RuntimeError('Execution is not bound to the selected source plan')
    right, left = capture('can0'), capture('can1')
    if right['states'] != [1]*7 or left['states'] != [0]*7:
        raise RuntimeError('Unexpected motor state')
    if max(right['actual_span_rad'] + left['actual_span_rad']) > .003:
        raise RuntimeError('Start is not stable')
    original = np.asarray(source['waypoints_rad'], dtype=float)
    current_reference = np.asarray(right['command_rad'], dtype=float)
    current_actual = np.asarray(right['actual_rad'], dtype=float)
    if np.max(abs(current_reference-original[-1])) > .0004 or np.max(abs(current_reference-current_actual)) > .06:
        raise RuntimeError('Retained reference is not the screened forward endpoint')
    points = original[::-1].copy()
    points[0] = current_reference
    if np.max(abs(np.diff(points, axis=0))) > .012:
        raise RuntimeError('Reverse waypoint discontinuity')
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    if not all(kin.within_limits(q, .02) for q in points):
        raise RuntimeError('Reference path exceeds joint limits')
    model_xyz = np.asarray([kin.forward(q)[:3,3] for q in points])
    gravity_chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    gravity_solver = kdl.ChainDynParam(gravity_chain, kdl.Vector(0,0,-9.81))
    torques = []
    for point in points:
        qa, g = kdl.JntArray(7), kdl.JntArray(7)
        for j, value in enumerate(point):
            qa[j] = float(value)
        if gravity_solver.JntToGravity(qa, g) < 0:
            raise RuntimeError('Gravity calculation failed')
        torques.append([g[j]*.75 for j in range(7)])
    peak = np.max(np.abs(np.asarray(torques)),axis=0)
    caps = np.asarray([6,6,3.5,3.5,2,1.5,1.5])
    rclpy.init()
    node = rclpy.create_node('screen_fixed_air_return_readonly')
    invalid = []
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError('MoveIt state validity unavailable')
        names = [f'openarm_{side}_joint{j}' for side in ('left','right') for j in range(1,8)]
        for seed_name, offset in (('reference',np.zeros(7)),('actual_offset',current_actual-current_reference)):
            for index, point in enumerate(points):
                q = point+offset
                if not kin.within_limits(q,.02):
                    invalid.append({'seed':seed_name,'index':index,'reason':'joint_limit'})
                    continue
                req = GetStateValidity.Request()
                req.group_name = 'right_arm'
                req.robot_state.is_diff = False
                req.robot_state.joint_state = JointState(name=names,position=left['actual_rad']+q.tolist())
                future = client.call_async(req)
                rclpy.spin_until_future_complete(node,future,timeout_sec=3)
                if not future.done() or future.result() is None or not future.result().valid:
                    invalid.append({'seed':seed_name,'index':index,'reason':'invalid_or_timeout'})
    finally:
        node.destroy_node()
        rclpy.shutdown()
    report = {'offline_only':True,'execution_allowed':False,'source_plan':str(source_path),
              'source_plan_sha256':hashlib.sha256(source_bytes).hexdigest(),
              'right':right,'left':left,'waypoints_rad':points.tolist(),
              'model_checks':len(points)*2,'model_invalid':invalid,
              'reference_model_delta_mm':((model_xyz[-1]-model_xyz[0])*1000).tolist(),
              'reference_model_z_range_m':[float(model_xyz[:,2].min()),float(model_xyz[:,2].max())],
              'gravity_requested_peak_abs_nm':peak.tolist(),'gravity_limits_nm':caps.tolist(),
              'gravity_no_clipping_predicted':bool(np.all(peak<=caps)),
              'duration_sec':8,'limitations':'Model-only scene/torque estimates; no real clearance or physical stop guarantee.'}
    with args.output.open('x') as output:
        json.dump(report,output,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('right','left','waypoints_rad')},indent=2))


if __name__=='__main__':
    main()
