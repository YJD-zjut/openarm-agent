from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'generated/stage3_vmax10_left_readonly_20261029'
CANDIDATE = ROOT / 'generated/stage3_right_j1_kp80_20261029'


def test_only_right_j1_write_selection_changes():
    relative = Path('src/openarm_hardware/src/v10_simple_hardware.cpp')
    old = (BASE / relative).read_text()
    expected = old.replace(
        '    arm_params.push_back({DEFAULT_KP[i], DEFAULT_KD[i], pos_commands_[i],',
        '    const double kp = (arm_prefix_ == "right_" && i == 0) ? 80.0 : DEFAULT_KP[i];\n'
        '    arm_params.push_back({kp, DEFAULT_KD[i], pos_commands_[i],', 1)
    assert expected != old
    assert (CANDIDATE / relative).read_text() == expected
    baseline = {p.relative_to(BASE) for p in (BASE / 'src').rglob('*') if p.is_file()}
    candidate = {p.relative_to(CANDIDATE) for p in (CANDIDATE / 'src').rglob('*') if p.is_file()}
    assert baseline == candidate
    assert [p for p in sorted(baseline) if (BASE / p).read_bytes() != (CANDIDATE / p).read_bytes()] == [relative]


def test_candidate_static_sdk_is_own_build():
    link = (CANDIDATE / 'build/openarm_hardware/CMakeFiles/openarm_hardware.dir/link.txt').read_text()
    assert str(CANDIDATE / 'install/openarm_can/lib/libopenarm_can.a') in link
    assert str(BASE / 'install') not in link
