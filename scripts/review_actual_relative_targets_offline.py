"""Compare saved reference/actual-relative IK goals. No ROS or CAN transport."""
import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from alignment.probe_ik import solve_probe_ik
from controllers.serial_chain_kinematics import SerialChainKinematics


def p_change(previous, proposed, kp):
    arrays = [np.asarray(v, float) for v in (previous, proposed, kp)]
    if any(v.shape != (7,) or not np.isfinite(v).all() for v in arrays):
        raise ValueError('Expected seven finite values')
    previous, proposed, kp = arrays
    if np.any(kp < 0):
        raise ValueError('Negative stiffness')
    return kp * (proposed - previous)


def continuous_path(kin, seed, goal):
    origin = kin.forward(seed)
    rotation = Rotation.from_matrix(origin[:3, :3].T @ goal[:3, :3]).as_rotvec()
    count = max(1, math.ceil(np.linalg.norm(goal[:3, 3]-origin[:3, 3])/.001),
                math.ceil(np.linalg.norm(rotation)/np.deg2rad(.1)))
    points = [np.array(seed, float)]
    for fraction in np.linspace(0, 1, count+1)[1:]:
        xyz = origin[:3, 3] + fraction*(goal[:3, 3]-origin[:3, 3])
        orientation = origin[:3, :3] @ Rotation.from_rotvec(fraction*rotation).as_matrix()
        points.append(solve_probe_ik(kin, points[-1], xyz, orientation))
    return np.array(points)


def tail_mean(rows, key):
    end = rows[-1]['t']
    return np.mean([r[key] for r in rows if r['t'] >= end-2], axis=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists(), 'Preserve prior results'
    execution = json.loads((args.capture_directory/'execution.json').read_text())
    assert execution['completed'] and execution['fault'] is None
    rows = [r for r in execution['samples'] if r['phase'] == 'endpoint_observation']
    assert rows and rows[-1]['t']-rows[0]['t'] >= 2
    actual = tail_mean(rows, 'actual_rad')
    reference = tail_mean(rows, 'command_rad')
    mit = json.loads((args.capture_directory/'mit_analysis_v2.json').read_text())
    kp = np.array([mit['joints'][str(j)]['phases']['endpoint_observation']['kp_values'][0]
                   for j in range(1, 8)])
    kin = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')
    ta, tc = kin.forward(actual), kin.forward(reference)
    report = {'execution_allowed': False, 'offline_only': True,
              'source': str(args.capture_directory), 'source_state_is_saved_not_live': True,
              'frame': 'openarm_body_link0', 'actual_rad': actual.tolist(),
              'reference_rad': reference.tolist(), 'encoded_kp': kp.tolist(),
              'reset_to_actual_p_change_sdk': p_change(reference, actual, kp).tolist(),
              'limitations': 'Instantaneous P difference at identical measured state with unchanged FF, velocity and damping; not shaft torque, equilibrium prediction or support handoff. No collision/physical validation. No deployable plan.',
              'cases': []}
    for distance in (-.020, .020):
        actual_goal = ta.copy()
        actual_goal[0, 3] += distance
        reference_goal = tc.copy()
        reference_goal[0, 3] += distance
        reference_path = continuous_path(kin, reference, reference_goal)
        actual_path = continuous_path(kin, actual, actual_goal)
        bridged_path = continuous_path(kin, reference, actual_goal)
        methods = {'reference_relative': reference_path,
                   'actual_relative_absolute_ik': actual_path,
                   'actual_relative_continuous_from_reference': bridged_path,
                   'legacy_added_reference_offset': actual_path + reference - actual}
        item = {'requested_actual_x_mm': distance*1000, 'methods': {}}
        for name, path in methods.items():
            endpoint = kin.forward(path[-1])
            item['methods'][name] = {
                'target_rad': path[-1].tolist(),
                'start_command_change_deg': np.degrees(path[0]-reference).tolist(),
                'initial_p_change_sdk': p_change(reference, path[0], kp).tolist(),
                'final_p_change_at_original_actual_sdk': p_change(reference, path[-1], kp).tolist(),
                'target_minus_reference_deg': np.degrees(path[-1]-reference).tolist(),
                'target_relative_to_actual_tcp_mm': ((endpoint[:3, 3]-ta[:3, 3])*1000).tolist(),
                'target_minus_actual_goal_mm': ((endpoint[:3, 3]-actual_goal[:3, 3])*1000).tolist(),
                'orientation_error_to_actual_goal_deg': float(np.degrees(Rotation.from_matrix(actual_goal[:3, :3].T@endpoint[:3, :3]).magnitude())),
                'largest_adjacent_joint_change_rad': float(np.max(abs(np.diff(path, axis=0)))),
                'all_within_model_joint_limits': all(kin.within_limits(q, .02) for q in path),
                'path_starts_at_retained_reference': bool(np.max(abs(path[0]-reference)) < 1e-12)}
        report['cases'].append(item)
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
