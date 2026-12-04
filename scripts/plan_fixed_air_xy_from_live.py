#!/usr/bin/env python3
"""Screen a retained-reference X path from fresh CAN state; never publish motion."""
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
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from alignment.probe_ik import solve_probe_ik
from screen_fixed_baseline_reentry import capture
from calibration.homing_hardware import make_gravity_chain


def plan_path(kin, reference, dx_m):
    origin = kin.forward(reference)
    points = [np.asarray(reference, dtype=float)]
    count = round(abs(dx_m)/.001)
    if count < 1 or abs(count*.001-abs(dx_m)) > 1e-9:
        raise ValueError('Use whole-mm displacement')
    for index in range(1, count+1):
        xyz = origin[:3, 3].copy()
        xyz[0] += dx_m * index/count
        points.append(solve_probe_ik(kin, points[-1], xyz, origin[:3, :3]))
    return np.asarray(points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dx-mm', type=int, choices=(-20, -10, 10, 20), default=20)
    parser.add_argument('--actual-origin-delta', action='store_true',
                        help='Screen actual-origin IK deltas added to retained reference; never execute')
    parser.add_argument('--frozen-plan', type=Path, help='Screen archived joint waypoints without resolving IK')
    args = parser.parse_args()
    right, left = capture('can0'), capture('can1')
    if right['states'] != [1]*7 or left['states'] != [0]*7:
        raise RuntimeError('Unexpected motor state')
    if max(right['actual_span_rad'] + left['actual_span_rad']) > .003:
        raise RuntimeError('Moving initial state')
    reference = np.asarray(right['command_rad'])
    actual = np.asarray(right['actual_rad'])
    if reference.shape != (7,) or np.max(abs(reference-actual)) > .06:
        raise RuntimeError('Missing reference or exceeding established tracking guard')
    kin = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', 'right')
    actual_points = plan_path(kin, actual, args.dx_mm/1000) if args.actual_origin_delta else None
    points = (None if args.frozen_plan else
              reference + (actual_points - actual) if args.actual_origin_delta else
              plan_path(kin, reference, args.dx_mm/1000))
    frozen_hash = None
    if args.frozen_plan:
        if args.actual_origin_delta:
            raise ValueError('Frozen and actual-origin modes cannot be combined')
        frozen_bytes = args.frozen_plan.read_bytes()
        frozen = json.loads(frozen_bytes)
        if frozen['requested_reference_dx_mm'] != args.dx_mm:
            raise ValueError('Frozen displacement differs')
        points = np.asarray(frozen['waypoints_rad'], dtype=float)
        if points.shape != (abs(args.dx_mm)+1, 7) or not np.isfinite(points).all():
            raise ValueError('Invalid frozen waypoints')
        if np.max(abs(points[0]-reference)) > .0004:
            raise RuntimeError('Frozen first command differs by more than one encoder count')
        frozen_hash = hashlib.sha256(frozen_bytes).hexdigest()
    if np.max(abs(np.diff(points, axis=0))) > .012 or not all(kin.within_limits(q, .02) for q in points):
        raise RuntimeError('Joint path continuity/limits failed')
    reference_poses = np.asarray([kin.forward(q)[:3, 3] for q in points])
    actual_pose = kin.forward(actual)
    rotation = kin.forward(points[0])[:3, :3]
    max_rotation_error = max(Rotation.from_matrix(rotation.T @ kin.forward(q)[:3, :3]).magnitude() for q in points)
    gravity_chain = make_gravity_chain(ROOT / 'generated/v10_bimanual_stock_gravity.urdf')
    gravity_solver = kdl.ChainDynParam(gravity_chain, kdl.Vector(0, 0, -9.81))
    gravity_rows = []
    for point in (np.concatenate((points, actual_points)) if args.actual_origin_delta else points):
        qa, torques = kdl.JntArray(7), kdl.JntArray(7)
        for i, value in enumerate(point):
            qa[i] = float(value)
        if gravity_solver.JntToGravity(qa, torques) < 0:
            raise RuntimeError('Gravity model calculation failed')
        gravity_rows.append([torques[i]*.75 for i in range(7)])
    gravity_peak = np.max(np.abs(gravity_rows), axis=0)
    gravity_caps = np.asarray([6, 6, 3.5, 3.5, 2, 1.5, 1.5])
    rclpy.init()
    node = rclpy.create_node('screen_fixed_air_xy_readonly')
    invalid = []
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError('MoveIt state validity service unavailable')
        names = [f'openarm_{side}_joint{j}' for side in ('left', 'right') for j in range(1,8)]
        for seed_name, offset in (('reference', np.zeros(7)), ('actual_offset', actual-reference)):
            for index, q in enumerate(points):
                tested = q + offset
                if not kin.within_limits(tested, .02):
                    invalid.append({'seed': seed_name, 'point': index, 'reason': 'joint_limit'})
                    continue
                request = GetStateValidity.Request()
                request.group_name = 'right_arm'
                request.robot_state.is_diff = False
                request.robot_state.joint_state = JointState(name=names, position=left['actual_rad']+tested.tolist())
                future = client.call_async(request)
                rclpy.spin_until_future_complete(node, future, timeout_sec=3)
                if not future.done() or future.result() is None or not future.result().valid:
                    invalid.append({'seed': seed_name, 'point': index, 'reason': 'invalid_or_timeout'})
    finally:
        node.destroy_node()
        rclpy.shutdown()
    result = {'offline_only': True, 'execution_allowed': False, 'right': right, 'left': left,
              'frame': kin.base_link, 'tip_frame': kin.tip_link, 'requested_reference_dx_mm': args.dx_mm,
              'path_semantics': ('actual_ik_delta_plus_retained_reference' if args.actual_origin_delta
                                 else 'retained_reference_origin'),
              'frozen_source': str(args.frozen_plan) if args.frozen_plan else None,
              'frozen_source_sha256': frozen_hash,
              'waypoints_rad': points.tolist(), 'model_checks': len(points)*2,
              'model_invalid': invalid, 'reference_model_delta_mm': ((reference_poses[-1]-reference_poses[0])*1000).tolist(),
              'goal_relative_to_current_actual_model_mm': ((reference_poses[-1]-actual_pose[:3,3])*1000).tolist(),
              'actual_offset_model_delta_mm': (((kin.forward(actual_points[-1])[:3,3]-actual_pose[:3,3])*1000).tolist()
                                               if args.actual_origin_delta else None),
              'reference_model_z_range_m': [float(reference_poses[:,2].min()), float(reference_poses[:,2].max())],
              'reference_model_orientation_error_deg': float(np.degrees(max_rotation_error)),
              'gravity_requested_peak_abs_nm': gravity_peak.tolist(),
              'gravity_limits_nm': gravity_caps.tolist(),
              'gravity_no_clipping_predicted': bool(np.all(gravity_peak <= gravity_caps)),
              'initial_reference_minus_actual_rad': (reference-actual).tolist(),
              'limits': 'Model only. Must independently screen gravity/scene and verify retained-reference stop/hold before any motion.'}
    with args.output.open('x') as output:
        json.dump(result, output, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('right','left','waypoints_rad')}, indent=2))


if __name__ == '__main__':
    main()
