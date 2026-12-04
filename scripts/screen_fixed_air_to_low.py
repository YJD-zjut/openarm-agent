#!/usr/bin/env python3
"""Read live state and screen one return-to-low segment; no motion transport."""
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
sys.path.insert(0, str(ROOT/'src'))
from calibration.homing_hardware import make_gravity_chain
from controllers.serial_chain_kinematics import SerialChainKinematics
from screen_fixed_baseline_reentry import capture


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--repeat-mid', action='store_true', help='Screen one low-to-mid repeat, not a matched-state baseline')
    p.add_argument('--return-analysis', type=Path, help='Bind a return-to-low start to a completed return capture')
    args = p.parse_args()
    original = json.loads((ROOT/'logs/fixed_baseline_reentry_screen_20261102_v3.json').read_text())
    right, left = capture('can0'), capture('can1')
    if right['states'] != [1]*7 or left['states'] != [0]*7:
        raise RuntimeError('Unexpected motor state')
    if max(right['actual_span_rad']+left['actual_span_rad']) > .003:
        raise RuntimeError('Start is moving')
    start = np.asarray(right['command_rad'])
    actual = np.asarray(right['actual_rad'])
    mid = np.asarray(original['targets_rad'][0])
    low = np.asarray(original['right']['command_rad'])
    expected = low if args.repeat_mid else mid
    if args.return_analysis is not None:
        if args.repeat_mid:
            raise RuntimeError('Return evidence cannot define a low-to-mid start')
        evidence = json.loads(args.return_analysis.read_text())
        raw_path = Path(evidence['source'])
        raw_bytes = raw_path.read_bytes()
        if hashlib.sha256(raw_bytes).hexdigest() != evidence['source_sha256']:
            raise RuntimeError('Return capture hash mismatch')
        execution = json.loads(raw_bytes)
        if not execution['completed'] or execution['fault'] is not None or execution['segment'] != 'air_x20_return':
            raise RuntimeError('No successful return capture')
        return_plan = json.loads(Path(execution['screen_path']).read_text())
        source_path = Path(return_plan['source_plan'])
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != return_plan['source_plan_sha256']:
            raise RuntimeError('Return source plan changed')
        if np.max(abs(np.asarray(return_plan['waypoints_rad'][-1])-mid)) > .001:
            raise RuntimeError('Recorded return did not target the archived mid pose')
        held = [row for row in evidence['snapshots'] if row['phase'] == 'post_publish']
        if not held or not evidence['observation_drift']['sufficient_observation']:
            raise RuntimeError('Return has no sufficient hold observation')
        expected = np.asarray(held[-1]['command_rad'])
        if np.max(abs(start-expected)) > .0004:
            raise RuntimeError('Live reference changed since the recorded return')
    target = mid if args.repeat_mid else low
    if np.max(abs(start-expected)) > .001 or np.max(abs(start-actual)) > .06:
        raise RuntimeError('Current reference is not at the screened pose or tracking guard exceeded')
    kin = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    gravity_chain = make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf')
    gravity = kdl.ChainDynParam(gravity_chain,kdl.Vector(0,0,-9.81))
    peak = np.zeros(7)
    invalid = []
    xyz = []
    rclpy.init()
    node = rclpy.create_node('screen_fixed_air_to_low_readonly')
    try:
        client = node.create_client(GetStateValidity,'/check_state_validity')
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError('MoveIt state validity unavailable')
        names = [f'openarm_{side}_joint{j}' for side in ('left','right') for j in range(1,8)]
        for seed_name, offset in (('reference',np.zeros(7)),('actual_offset',actual-start)):
            for index, fraction in enumerate(np.linspace(0,1,121)):
                q = start+fraction*(target-start)+offset
                if not kin.within_limits(q,.02):
                    invalid.append({'seed':seed_name,'index':index,'reason':'joint_limit'})
                    continue
                xyz.append(kin.forward(q)[:3,3])
                qa, torques = kdl.JntArray(7), kdl.JntArray(7)
                for j, value in enumerate(q):
                    qa[j] = float(value)
                if gravity.JntToGravity(qa,torques)<0:
                    raise RuntimeError('Gravity calculation failed')
                peak = np.maximum(peak,np.abs([torques[j]*.75 for j in range(7)]))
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
    caps = np.asarray([6,6,3.5,3.5,2,1.5,1.5])
    xyz = np.asarray(xyz)
    report = {'offline_only':True,'execution_allowed':False,'right':right,'left':left,
              'mode':'repeat_mid' if args.repeat_mid else 'return_low',
              'start_reference_evidence':str(args.return_analysis) if args.return_analysis else None,
              'start_rad':start.tolist(),'target_rad':target.tolist(),
              'duration_sec':12,'model_checks':242,'model_invalid':invalid,
              'model_tcp_z_range_m':[float(xyz[:,2].min()),float(xyz[:,2].max())],
              'gravity_requested_peak_abs_nm':peak.tolist(),'gravity_limits_nm':caps.tolist(),
              'gravity_no_clipping_predicted':bool(np.all(peak<=caps)),
              'limitations':'Fresh model screen only; physical clearance, support and stop/hold require separate confirmation. No motion authorized by this file.'}
    with args.output.open('x') as output:
        json.dump(report,output,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('right','left','start_rad','target_low_rad')},indent=2))


if __name__=='__main__':
    main()
