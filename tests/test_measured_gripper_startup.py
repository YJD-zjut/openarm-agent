"""Offline regression: no ROS, CAN or hardware commands."""
from pathlib import Path
import math
import subprocess
ROOT=Path(__file__).resolve().parents[1]
WS=ROOT/'generated/stage3_gripper_measured_start_v2_20261130'
SRC=WS/'src/openarm_hardware/src/v10_simple_hardware.cpp'
def test_actual_cpp_mapping_full_stroke(tmp_path):
    s=SRC.read_text()
    a=s.index('double OpenArm_v10HW::joint_to_motor_radians(')
    b=s.index('double OpenArm_v10HW::motor_radians_to_joint(',a)
    end=s.index('\n}',b)+2
    funcs=s[a:end].replace('OpenArm_v10HW::','')
    code='#include <algorithm>\n#include <cmath>\n#include <cassert>\nconstexpr double GRIPPER_JOINT_1_POSITION=0, GRIPPER_JOINT_0_POSITION=.044, GRIPPER_MOTOR_1_RADIANS=-M_PI/3;\n'+funcs+"\nint main(){for(int i=0;i<=1000;i++){double q=.044*i/1000; assert(std::abs(motor_radians_to_joint(joint_to_motor_radians(q))-q)<1e-12);} assert(joint_to_motor_radians(0)==0); assert(joint_to_motor_radians(.0001)<0); }"
    f=tmp_path/'test.cpp'; f.write_text(code)
    subprocess.run(['g++','-std=c++17',str(f),'-o',str(tmp_path/'check')],check=True)
    subprocess.run([str(tmp_path/'check')],check=True)
def test_no_forced_zero_or_small_command_mask():
    s=SRC.read_text()
    assert 'pos_commands_[ARM_DOF] = GRIPPER_STARTUP_POSITION' not in s
    assert 'commanded_joint = GRIPPER_STARTUP_POSITION' not in s
    assert 'std::abs(commanded_joint - gripper_startup_command_) > 0.002' not in s
    assert 'pos_commands_[ARM_DOF] = pos_states_[ARM_DOF]' in s
    assert 'gripper_hold_startup_ = false;' in s
def test_only_gripper_changed():
    import difflib
    old=(ROOT/'generated/stage3_encoder_observer_20261109/src/openarm_hardware/src/v10_simple_hardware.cpp').read_text()
    changes=[x for x in difflib.unified_diff(old.splitlines(),SRC.read_text().splitlines()) if x[:1] in ('+','-') and x[:3] not in ('+++','---')]
    assert not any('DEFAULT_KP[' in x or 'DEFAULT_KD[' in x or 'gravity_' in x or 'enable_all' in x for x in changes)
def test_checker_preserves_freshness_and_state_guards():
    s=(ROOT/'scripts/validate_stage3_measured_gripper_startup.py').read_text()
    assert "'Gripper startup target differs from measured opening'" in s
    assert "'Gripper not disabled'" in s and "'Stale gripper feedback'" in s
    assert "'Gripper outside mechanical travel'" in s
    assert "'Gripper not near original startup position'" not in s
def test_controller_seeds_measured_target():
    s=(WS/'staging/humble_gripper_controller_reference.hpp').read_text()
    assert 'command_struct_.position_ = joint_position_state_interface_->get().get_value();' in s

def test_restart_environment_resolves_candidate(tmp_path):
    script=(WS/'restart_command.sh').read_text()
    setup=script.split('exec ros2 launch')[0]
    probe=setup+"\npython3 -c \"from ament_index_python.packages import get_package_prefix; print(get_package_prefix('openarm_hardware'))\"\n"
    result=subprocess.run(['bash','-c',probe],cwd=ROOT,text=True,capture_output=True,check=True)
    assert result.stdout.strip()==str(WS/'install/openarm_hardware')

def test_configure_switches_feedback_before_sync():
    s=SRC.read_text()
    a=s.index('OpenArm_v10HW::on_configure(')
    b=s.index('OpenArm_v10HW::export_state_interfaces()',a)
    configure=s[a:b]
    assert configure.index('CallbackMode::STATE') < configure.index('openarm_->refresh_all()') < configure.index('sync_commands_to_current_state()')
