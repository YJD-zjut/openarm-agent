#!/usr/bin/env python3
"""Prepare isolated transport repair from sealed Kp66; no robot I/O."""
import hashlib
import json
from pathlib import Path
import shutil
import difflib

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'generated/stage3_vmax10_left_readonly_20261029'
OUT = ROOT/'generated/stage3_transport_repair_20261105'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    original = json.loads((BASE/'staging/manifest.json').read_text())
    assert sha(Path(original['library'])) == original['library_sha256']
    for r in original['source_files']:
        assert sha(BASE/r['path']) == r['sha256']
    OUT.mkdir(exist_ok=False)
    shutil.copytree(BASE/'src', OUT/'src')
    for rel in ['include/openarm/canbus/bounded_send.hpp', 'include/openarm/canbus/can_socket.hpp',
                'src/openarm/canbus/can_socket.cpp']:
        shutil.copy2(Path('/home/yjd/openarm_ws/src/openarm_can')/rel, OUT/'src/openarm_can'/rel)
    for rel in ['include/openarm/damiao_motor/dm_motor.hpp','src/openarm/damiao_motor/dm_motor.cpp']:
        p = OUT/'src/openarm_can'/rel
        s = p.read_text()
        if rel.endswith('.hpp'):
            s=s.replace('#include <cstdint>', '#include <cstdint>\n#include <chrono>',1)
            s=s.replace('    int get_state_tmos()', '    std::chrono::steady_clock::time_point get_state_update_time() const { return state_update_time_; }\n    int get_state_tmos()',1)
            s=s.replace('    int state_tmos_, state_trotor_;', '    int state_tmos_, state_trotor_;\n    std::chrono::steady_clock::time_point state_update_time_{};',1)
        else:
            s=s.replace('void Motor::update_state(double q, double dq, double tau, int tmos, int trotor) {',
                        'void Motor::update_state(double q, double dq, double tau, int tmos, int trotor) {\n    state_update_time_ = std::chrono::steady_clock::now();',1)
        p.write_text(s)
    hw=OUT/'src/openarm_hardware'
    shutil.copy2('/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/include/openarm_hardware/feedback_poll_gate.hpp', hw/'include/openarm_hardware/feedback_poll_gate.hpp')
    p=hw/'include/openarm_hardware/v10_simple_hardware.hpp'
    s=p.read_text().replace('#include <chrono>', '#include <chrono>\n#include "openarm_hardware/feedback_poll_gate.hpp"',1)
    s=s.replace('class OpenArm_v10HW : public hardware_interface::SystemInterface {',
                'class OpenArm_v10HW : public hardware_interface::SystemInterface {\n  FeedbackPollGate feedback_poll_gate_;',1)
    p.write_text(s)
    p=hw/'src/v10_simple_hardware.cpp'
    s=p.read_text()
    old='''  // Receive all motor states
  openarm_->refresh_all();
  openarm_->recv_all();'''
    source=Path('/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    start=source.index('  // MIT commands already produce feedback.')
    stop=source.index('  // Read arm joint states',start)
    assert s.count(old)==1
    s=s.replace(old,source[start:stop].rstrip(),1)
    p.write_text(s)
    # Control write path and all gain/force constants must be byte-identical.
    old_hw=(BASE/'src/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    assert s[s.index('hardware_interface::return_type OpenArm_v10HW::write('):] == old_hw[old_hw.index('hardware_interface::return_type OpenArm_v10HW::write('):]
    stage=OUT/'staging'; stage.mkdir()
    config=ROOT/'logs/existing_gripper_bringup_20261029/right_hand_unconfigured.yaml'
    shutil.copy2(config,stage/'right_hand_unconfigured.yaml')
    changes=[]
    for p in sorted((OUT/'src').rglob('*')):
        if not p.is_file(): continue
        rel=p.relative_to(OUT); before=BASE/rel
        if not before.exists() or sha(before)!=sha(p):
            changes.append(str(rel))
            with (stage/'transport.diff').open('a') as f:
                f.writelines(difflib.unified_diff(before.read_text().splitlines(True) if before.exists() else [],p.read_text().splitlines(True),fromfile='baseline/'+str(rel),tofile='candidate/'+str(rel)))
    plan=dict(workspace=str(OUT),baseline_workspace=str(BASE),baseline_library_sha256=original['library_sha256'],
              config=str(stage/'right_hand_unconfigured.yaml'),config_sha256=sha(config),
              gravity_model=original['gravity_model'],gravity_model_sha256=original['gravity_model_sha256'],
              archived_gains=original['archived_gains'],modified_files=changes,
              source_files=[dict(path=str(p.relative_to(OUT)),sha256=sha(p)) for p in sorted((OUT/'src').rglob('*')) if p.is_file()],
              control_write_path_identical=True,hardware_deployed=False)
    (stage/'prebuild_manifest.json').write_text(json.dumps(plan,indent=2))
    print(json.dumps(dict(workspace=str(OUT),changed_files=changes),indent=2))


if __name__=='__main__':
    main()
