"""Model-only new J5 posture path for J6 diagnosis; never sends robot targets."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))


def roll_path(reference, delta=.35):
    reference = np.asarray(reference, float)
    if reference.shape != (7,) or not np.isfinite(reference).all():
        raise ValueError('Seven finite reference positions required')
    if not np.isfinite(delta) or not 0 < abs(delta) <= .35:
        raise ValueError('Posture contrast must be nonzero and at most0.35rad')
    path = np.tile(reference, (121, 1))
    path[:, 4] += np.linspace(0, delta, len(path))
    return path


def main():
    import PyKDL as kdl
    import rclpy
    from moveit_msgs.srv import GetStateValidity
    from sensor_msgs.msg import JointState
    from calibration.homing_hardware import make_gravity_chain
    from controllers.serial_chain_kinematics import SerialChainKinematics

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    snapshot = json.loads(args.snapshot.read_text())
    assert snapshot['passive_only'] and snapshot['stable_feedback']
    actual = np.array(snapshot['actual_rad'])
    reference = np.array(snapshot['reference_rad'])
    left = snapshot['left_rad']
    path = roll_path(reference)
    model = ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin = SerialChainKinematics.from_urdf_file(model, 'right')
    chain = make_gravity_chain(model)
    solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))

    def gravity(q):
        qa, g = kdl.JntArray(7), kdl.JntArray(7)
        for i, v in enumerate(q):
            qa[i] = float(v)
        assert solver.JntToGravity(qa, g) >= 0
        return np.array([g[i] for i in range(7)])

    caps = np.array([6, 6, 3.5, 3.5, 2, 1.5, 1.5])
    torques, tcp, invalid, checks = [], [], [], 0
    rclpy.init()
    node = rclpy.create_node('j6_posture_contrast_model_only')
    try:
        client = node.create_client(GetStateValidity, '/check_state_validity')
        assert client.wait_for_service(timeout_sec=5)
        for seed in (reference, actual):
            for index, offset in enumerate(path-reference):
                q = seed + offset
                assert kin.within_limits(q, .05)
                torques.append(gravity(q)*.75)
                tcp.append(kin.forward(q)[:3, 3])
                for opening in (0., .044):
                    req = GetStateValidity.Request()
                    req.robot_state.is_diff = False
                    req.robot_state.joint_state = JointState(
                        name=[f'openarm_{side}_joint{i}' for side in ('left', 'right') for i in range(1, 8)] + ['openarm_left_finger_joint1', 'openarm_right_finger_joint1'],
                        position=list(left)+q.tolist()+[opening, opening])
                    future = client.call_async(req)
                    rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                    assert future.done() and future.result() is not None
                    checks += 1
                    if not future.result().valid:
                        invalid.append({'sample': index, 'opening': opening})
        report = {
            'artifact_type': 'NEW_POSTURE_PREVIEW_NOT_EXECUTABLE',
            'execution_allowed': False, 'snapshot': str(args.snapshot),
            'frame': 'openarm_body_link0', 'model_path': str(model),
            'actual_start_rad': actual.tolist(), 'reference_start_rad': reference.tolist(),
            'left_rad': left, 'candidate_target_rad': path[-1].tolist(),
            'joint_path_rad': path.tolist(), 'only_j5_reference_changes': True,
            'candidate_duration_sec': 8,
            'quintic_peak_joint_speed_rad_s': .35*1.875/8,
            'model_checks': checks, 'invalid_samples': invalid,
            'model_collision_free': not invalid,
            'gravity_scaled_peak_abs': np.max(abs(np.array(torques)), axis=0).tolist(),
            'gravity_caps': caps.tolist(),
            'gravity_no_clipping_predicted': bool(np.all(abs(np.array(torques)) < caps)),
            'reference_j6_gravity_before_after': [float(gravity(reference)[5]), float(gravity(path[-1])[5])],
            'actual_offset_scenario_j6_gravity_before_after': [float(gravity(actual)[5]), float(gravity(actual+path[-1]-reference)[5])],
            'reference_tcp_delta_mm': ((kin.forward(path[-1])[:3, 3]-kin.forward(reference)[:3, 3])*1000).tolist(),
            'sampled_tcp_xyz_min_m': np.min(tcp, axis=0).tolist(),
            'sampled_tcp_xyz_max_m': np.max(tcp, axis=0).tolist(),
            'physical_collision_and_load_verified': False,
            'robot_kinematics_independently_verified': False,
            'note': 'Finite new joint-space path, not historical replay. Gravity is a model estimate. Fresh state, environment review and separate approval required before any physical execution.'}
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
        print(json.dumps({key: value for key, value in report.items() if key != 'joint_path_rad'}, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
