"""Offline audit only: replay archived replies through the existing codec binary.

No sockets, ROS, parameter writes or hardware commands.
"""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'results/mit_diagnosis_20261109'


def main():
    output = BASE / 'encoder_readiness_review/result.json'
    if output.exists():
        raise FileExistsError(output)
    registers = json.loads((BASE / 'seven_joint_encoder_registers.json').read_text())
    codec = BASE / 'upstream_source_audit/codec_current'
    cases = [(j, name, registers['motors'][str(j)][name]['response_hex'])
             for j in range(1, 8) for name in ('p_m', 'xout')]
    replay = subprocess.run([str(codec)], input=''.join(
        f'F {j} {name_hex}\n' for j, _, name_hex in cases),
        text=True, capture_output=True, check=True)
    decoded = replay.stdout.splitlines()
    assert len(decoded) == len(cases)
    examples = []
    for (j, name, payload), line in zip(cases, decoded):
        q = float(line.split()[0])
        assert abs(q - (-12.5 + 0x33 * 25 / 65535)) < 1e-12
        examples.append(dict(joint=j, field=name, archived_reply_hex=payload,
                             state_parser_position_rad=q))
    counts = dict(total_frames=0, parameter_requests=0,
                  parameter_replies=0, normal_joint_feedback=0)
    raw = ROOT / 'logs/A_H5_D415_20261109_01/raw_can.jsonl'
    for line in raw.open():
        frame = json.loads(line)
        d = bytes.fromhex(frame['data'])
        counts['total_frames'] += 1
        if len(d) != 8:
            continue
        identity = int.from_bytes(d[:2], 'little')
        is_param = 1 <= identity <= 8 and d[2] in (0x33, 0x55)
        if frame['id'] == 0x7ff and is_param:
            counts['parameter_requests'] += 1
        if 17 <= frame['id'] <= 24:
            if is_param and identity == frame['id'] - 16:
                counts['parameter_replies'] += 1
            elif d[0] & 15 == frame['id'] - 16:
                counts['normal_joint_feedback'] += 1
    sources = [codec, raw, BASE / 'seven_joint_encoder_registers.json',
               ROOT / 'generated/stage3_j2_j3_gain_interface_v4_20261109/src/openarm_can/src/openarm/damiao_motor/dm_motor_control.cpp',
               ROOT / 'generated/stage3_j2_j3_gain_interface_v4_20261109/src/openarm_can/src/openarm/damiao_motor/dm_motor_device.cpp']
    report = dict(offline_only=True, hardware_commands_sent=0,
                  archived_parameter_reply_replay=examples, H5_raw_scan=counts,
                  live_parameter_polling_ready=False,
                  historical_H5_query_contamination_observed=bool(
                      counts['parameter_requests'] or counts['parameter_replies']),
                  limitation='Archived replay proves unsafe decoding path, not that a query occurred in H5. Missing capture frames cannot be excluded by this scan.',
                  sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('sha256', 'archived_parameter_reply_replay')}, indent=2))
    print('Replayed archived replies:', len(examples), 'decoded false position:', examples[0]['state_parser_position_rad'])


if __name__ == '__main__':
    main()
