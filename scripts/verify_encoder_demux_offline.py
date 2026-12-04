"""Compile and replay the isolated candidate, without CAN or ROS access."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / 'generated/mit_encoder_demux_offline_20261109'


def main():
    output = ROOT / 'results/mit_diagnosis_20261109/encoder_readiness_review/demux_verification_latched.json'
    if output.exists():
        raise FileExistsError(output)
    spec = importlib.util.spec_from_file_location('observer', CANDIDATE / 'observer_demux.py')
    observer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(observer)
    sdk = CANDIDATE / 'openarm_can'
    sources = [ROOT / 'tests/offline_encoder_demux_20261109.cpp'] + [
        sdk / 'src/openarm/damiao_motor' / name for name in (
            'dm_motor.cpp', 'dm_motor_control.cpp', 'dm_motor_device.cpp')]
    binary = CANDIDATE / 'offline_demux_test'
    subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-pthread', '-I',
                    str(sdk / 'include'), *map(str, sources), '-o', str(binary)], check=True)
    rows = []
    for line in (ROOT / 'logs/A_H5_D415_20261109_01/raw_can.jsonl').open():
        frame = json.loads(line)
        data = bytes.fromhex(frame['data'])
        if observer.classify_reply(frame['id'], data) == 'feedback':
            rows.append(f"{frame['id'] - 16} {frame['data']}\n")
    normal_count = len(rows)
    registers = json.loads((ROOT / 'results/mit_diagnosis_20261109/seven_joint_encoder_registers.json').read_text())
    for j in range(1, 8):
        for name in ('p_m', 'xout'):
            payload = registers['motors'][str(j)][name]['response_hex']
            assert observer.classify_reply(16+j, bytes.fromhex(payload)) == 'parameter'
            rows.append(f'-{j} {payload}\n')
        assert observer.classify_reply(16+j, bytes([0x10+j, 0x80, 0x33, 0x7f, 0xf8, 0, 30, 30])) == 'feedback'
    run = subprocess.run([str(binary)], input=''.join(rows), text=True, capture_output=True, check=True)
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sources + [binary, CANDIDATE / 'observer_demux.py']}
    report = dict(offline_only=True, deployed=False, hardware_commands_sent=0,
                  normal_feedback_exact_replay=normal_count, archived_parameter_replies=14,
                  checks=run.stdout.strip(), sha256=hashes,
                  limitations=['Timeout latches pending request; no rearm. Protocol still lacks sequence IDs for successful repeated reads.',
                               'Disabled feedback with a parameter-identical byte envelope is intrinsically ambiguous.',
                               'No integrated ROS, timing, bus-load or hardware verification; not deployment-ready.'])
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'sha256'}, indent=2))


if __name__ == '__main__':
    main()
