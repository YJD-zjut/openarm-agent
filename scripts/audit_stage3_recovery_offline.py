#!/usr/bin/env python3
"""Recover Stage 3 evidence and an unchanged archived build candidate, offline."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile

ROOT = Path(__file__).resolve().parents[1]
HOME = Path('/home/yjd')
ARCHIVE = HOME / 'openarm_ws/openarm_ws_code_only_2026-04-30.tar.gz'
OUTPUT = ROOT / 'generated/stage3_recovery_20261023'
SESSION = HOME / '.codex_backup_20260716_142043/sessions/2026/05/27/rollout-2026-05-27T18-08-36-019e68e8-516d-7073-9aef-d33db2a4d438.jsonl'


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    OUTPUT.mkdir(exist_ok=False)
    evidence = OUTPUT / 'evidence'
    evidence.mkdir()
    mappings = {'openarm_ws/src/openarm_can/': 'openarm_can',
                'openarm_ws/src/openarm_ros2/openarm_hardware/': 'openarm_hardware',
                'openarm_ws/src/openarm_ros2/openarm_bringup/': 'openarm_bringup'}
    files = []
    with tarfile.open(ARCHIVE) as archive:
        for member in archive:
            for prefix, package in mappings.items():
                if not member.name.startswith(prefix) or not member.isfile():
                    continue
                relative = PurePosixPath(member.name[len(prefix):])
                assert not relative.is_absolute() and '..' not in relative.parts
                target = OUTPUT / 'src' / package / str(relative)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open('xb') as dest:
                    shutil.copyfileobj(source, dest)
                files.append({'archive_member': member.name,
                              'path': str(target.relative_to(OUTPUT)), 'sha256': sha(target)})
    backup = HOME / 'openarm_ws/openarm_skill_graph_demo'
    source_copies = []
    for relative in ['config/robot_config.yaml', 'config/teaching_points.yaml',
                     'src/main.py', 'src/robot/openarm_client.py',
                     'src/executors/scripted_executor.py', 'src/evaluators/pose_evaluator.py',
                     'src/evaluators/grasp_evaluator.py']:
        source = backup / relative
        target = evidence / 'july_project_copy' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        source_copies.append({'source': str(source), 'path': str(target.relative_to(OUTPUT)), 'sha256': sha(target)})
    sender = HOME / 'openarm_ws/src/openarm_teleop/script/send_joint_target.py'
    shutil.copyfile(sender, evidence / 'send_joint_target_retained.py')
    launch_log = HOME / '.ros/log/2026-07-06-15-34-49-037485-Jolyne-33780/launch.log'
    shutil.copyfile(launch_log, evidence / 'stage3_success_launch.log')
    sender_logs = []
    for name in ['python3_34264_1783323425543.log', 'python3_34316_1783323432340.log',
                 'python3_34372_1783323437155.log', 'python3_34480_1783323444799.log']:
        source = HOME / '.ros/log' / name
        shutil.copyfile(source, evidence / name)
        sender_logs.append({'source': str(source), 'text': source.read_text()})
    history = HOME / '.codex_backup_20260716_142043/history.jsonl'
    selected = []
    for index, line in enumerate(history.open(), 1):
        if index in [634, 698, 700, 701, 727, 728, 729]:
            row = json.loads(line)
            selected.append({'source_line': index, **row})
    (evidence / 'relevant_operator_history.json').write_text(json.dumps(selected, ensure_ascii=False, indent=2))
    # Retain only the relevant source extracts, not entire conversations or credentials.
    excerpts = []
    for index, line in enumerate(SESSION.open(), 1):
        if index == 2180:
            row = json.loads(line)
            excerpts.append({'source': str(SESSION), 'source_line': index,
                             'timestamp': row['timestamp'],
                             'hardware_source_lines': [s for s in row['payload']['output'].splitlines()
                                                       if '/openarm_hardware/' in s]})
    (evidence / 'hardware_historical_extract.json').write_text(json.dumps(excerpts, indent=2))
    header = (OUTPUT / 'src/openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp').read_text()
    gains = {}
    for name in ['DEFAULT_KP', 'DEFAULT_KD']:
        match = re.search(r'\b'+name+r'\s*=\s*\{([^}]+)\}', header)
        gains[name] = [float(x.strip()) for x in match.group(1).split(',') if x.strip()][:7]
    assert gains['DEFAULT_KP'] == [60, 60, 55, 48, 12, 12, 12]
    cpp = (OUTPUT / 'src/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    assert 'gravity_compensation_enabled_' not in cpp and 'position_integral_' not in cpp
    run_rows = []
    for path in sorted((ROOT / 'logs/runs').glob('20260706_*.json')):
        row = json.loads(path.read_text())
        if row.get('mode') != 'real' or row.get('dry_run', True):
            continue
        run_rows.append({'path': str(path), 'run_id': row['run_id'],
                         'result': row.get('result'),
                         'skills': [{'skill': s['skill'], 'status': s.get('status'),
                                     'target': s.get('target_pose')} for s in row.get('skill_trace', [])]})
    runtime = []
    for maps in Path('/proc').glob('[0-9]*/maps'):
        try:
            paths = sorted({line.split()[-1] for line in maps.read_text().splitlines()
                            if 'libopenarm_hardware.so' in line})
            if paths:
                runtime.append({'pid': int(maps.parent.name), 'libraries': paths})
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
    result = {'scope': 'Offline evidence and source recovery; no ROS/CAN or deployment',
              'archive': str(ARCHIVE), 'archive_sha256': sha(ARCHIVE),
              'source_files': files, 'project_copies': source_copies,
              'gains_archived_candidate': gains, 'real_non_dry_runs': run_rows,
              'success_launch_log': str(launch_log), 'sender_logs': sender_logs,
              'sender_retained_sha256': sha(sender), 'current_runtime': runtime,
              'historical_binary_hash_known': False,
              'candidate_is_bit_exact_stage3_environment': False,
              'candidate_has_model_gravity_or_position_integral': False}
    (OUTPUT / 'AUDIT.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({'output': str(OUTPUT), 'archive_files_recovered': len(files),
                      'archived_gains': gains, 'real_non_dry_run_count': len(run_rows),
                      'historical_runtime_hash_known': False, 'deployment_performed': False}, indent=2))


if __name__ == '__main__':
    main()
