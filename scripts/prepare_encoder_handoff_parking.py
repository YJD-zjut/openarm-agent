"""Prepare one immutable low-pose return from fresh passive feedback; no sends."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import PyKDL as kdl

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'src')]
from prepare_mit_a_reentry import design
from controllers.serial_chain_kinematics import SerialChainKinematics
from calibration.homing_hardware import make_gravity_chain
from analyze_mit_tracking_offline import decode_feedback, decode_command
from evaluate_mit_fixed_trial import encoding_profile


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    folder = ROOT/'results/mit_diagnosis_20261109/encoder_readiness_review'
    output = folder/'parking_plan.json'
    if output.exists():
        raise FileExistsError(output)
    capture = folder/'parking_prepare_capture.jsonl'
    rows = [json.loads(line) for line in capture.open()]
    ranges_file = ROOT/'results/mit_diagnosis_20261109/seven_joint_drive_registers.json'
    ranges = encoding_profile(json.loads(ranges_file.read_text()))
    actual, reference = [], []
    for joint in range(1, 9):
        limits = ranges[joint] if joint <= 7 else (30, 10)
        feedback = [decode_feedback(bytes.fromhex(r['data']), *limits, joint)
                    for r in rows if r['id'] == 16+joint and len(bytes.fromhex(r['data'])) == 8]
        commands = [decode_command(bytes.fromhex(r['data']), *limits)
                    for r in rows if r['id'] == joint and len(bytes.fromhex(r['data'])) == 8]
        assert feedback and commands and {r['state'] for r in feedback} == {1}
        assert np.ptp([r['q'] for r in feedback]) < .003
        assert np.ptp([r['q'] for r in commands]) == 0
        if joint <= 7:
            assert {r['kp_code'] for r in commands} == {[540,540,495,475,108,163,108][joint-1]}
            assert {r['kd_code'] for r in commands} == {[2293,2129,1638,1474,655,573,491][joint-1]}
            assert {r['v_code'] for r in commands} == {2047}
            actual.append(feedback[-1]['q'])
            reference.append(commands[-1]['q'])
    assert np.max(np.abs(np.array(actual)-reference)) < .06
    model = ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin = SerialChainKinematics.from_urdf_file(model, 'right')
    # Reuse only the historical low-pose destination, never its starting state.
    target_file = ROOT/'results/mit_daily_20261109/entry_plan.json'
    target = json.loads(target_file.read_text())['start_reference_rad']
    template = json.loads((ROOT/'results/mit_daily_20261109/v4_parking_plan.json').read_text())
    plan = {**template, **design(kin, reference, actual, target, 56, 12)}
    executor = ROOT/'scripts/run_encoder_handoff_parking_once.py'
    manifest_file = ROOT/'generated/stage3_j2_j3_gain_interface_v4_20261109/staging/manifest.json'
    manifest = json.loads(manifest_file.read_text())
    assert sha(manifest['library']) == manifest['library_sha256']
    assert sha(manifest['config']) == manifest['config_sha256']
    for item in manifest['source_files']:
        assert sha(Path(manifest['workspace'])/item['path']) == item['sha256']
    chain = make_gravity_chain(model)  # Must outlive the KDL solver.
    solver = kdl.ChainDynParam(chain, kdl.Vector(0, 0, -9.81))
    peak = np.zeros(7)
    min_z = float('inf')
    offset = np.array(actual)-reference
    for sample in plan['samples']:
        for delta in (np.zeros(7), offset):
            pose = np.array(sample['q'])+delta
            min_z = min(min_z, float(kin.forward(pose)[2, 3]))
            q, tau = kdl.JntArray(7), kdl.JntArray(7)
            for j in range(7): q[j] = float(pose[j])
            assert solver.JntToGravity(q, tau) >= 0
            peak = np.maximum(peak, np.abs([tau[j]*.75 for j in range(7)]))
    assert np.all(peak <= [6,6,3.5,3.5,2,1.5,1.5])
    plan.update(executor_script=str(executor.relative_to(ROOT)), executor_sha256=sha(executor),
                trajectory_purpose='reviewed_clear_air_parking_for_encoder_handoff',
                deployment_manifest=str(manifest_file), capture_source=str(capture),
                capture_sha256=sha(capture), model_height_floor_m=min_z-.005,
                gravity_peak_requested_sdk=peak.tolist(), gravity_no_clipping_model=True,
                initial_condition_policy='captured_retained_error_no_reset',
                parameter_queries_during_motion=False, automatic_driver_switch=False,
                automatic_disable=False, automatic_retry=False,
                ranges_source=str(ranges_file), ranges_sha256=sha(ranges_file),
                historical_goal_source=str(target_file), historical_goal_source_sha256=sha(target_file))
    for name in plan['additional_artifacts_sha256']:
        plan['additional_artifacts_sha256'][name] = sha(ROOT/name)
    for path in (capture, ranges_file, Path(__file__), target_file, manifest_file):
        plan['additional_artifacts_sha256'][str(path.relative_to(ROOT))] = sha(path)
    output.write_text(json.dumps(plan, indent=2)+'\n')
    summary = {k: plan[k] for k in ('motion_duration_sec', 'hold_duration_sec', 'start_actual_rad',
                'target_reference_rad', 'peak_velocity_rad_s', 'peak_acceleration_rad_s2',
                'reference_model_start_xyz_m', 'reference_model_end_xyz_m',
                'gravity_peak_requested_sdk', 'model_height_floor_m')}
    summary.update(plan_sha256=sha(output), hardware_commands_sent=0,
                   requires_specific_motion_confirmation=True)
    (folder/'parking_plan_summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
