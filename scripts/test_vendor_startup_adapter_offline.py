#!/usr/bin/env python3
"""Compile the actual activation function against fake IO, without ROS or CAN."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / 'generated/vendor_startup_adapter_20261023'

PREAMBLE = r'''
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cmath>
#include <memory>
#include <thread>
#include <vector>
#include <string>
#include <limits>
#define RCLCPP_INFO(...) ((void)0)
#define RCLCPP_ERROR(...) ((void)0)
namespace hardware_interface { enum class CallbackReturn { SUCCESS, ERROR }; enum class return_type { OK }; }
namespace rclcpp_lifecycle { struct State {}; }
namespace rclcpp { struct Time { Time(int) {} }; struct Duration { static Duration from_seconds(double) {return {};} }; }
namespace openarm::damiao_motor { enum class CallbackMode { STATE }; struct MITParam { double kp,kd,q,dq,tau; }; }
struct Motor { uint64_t count=5; uint64_t get_state_update_count() const {return count;} };
struct Group { std::vector<Motor> motors; std::vector<openarm::damiao_motor::MITParam> sent; auto& get_motors() {return motors;} void mit_control_all(const std::vector<openarm::damiao_motor::MITParam>& p) {sent=p;} };
struct IO {
 Group arm{std::vector<Motor>(7)}, gripper{std::vector<Motor>(1)};
 std::vector<std::string> events;
 auto& get_arm() {return arm;} auto& get_gripper() {return gripper;}
 void set_callback_mode_all(openarm::damiao_motor::CallbackMode) {}
 void enable_all() {events.push_back("enable");}
 void disable_all() {events.push_back("disable");}
 void recv_all(int=0) {events.push_back("recv");}
};
class OpenArm_v10HW {
 public:
 using CallbackReturn=hardware_interface::CallbackReturn;
 static constexpr size_t ARM_DOF=7;
 bool hand_=true;
 bool startup_target_ready_=false;
 std::vector<std::string> joint_names_=std::vector<std::string>(8);
 std::vector<double> DEFAULT_KP{50,20,20,20,5,5,5}, DEFAULT_KD{2.75,2.5,.7,.4,.7,.6,.5};
 double GRIPPER_DEFAULT_KP=15, GRIPPER_DEFAULT_KD=1;
 double joint_to_motor_radians(double q) {return q/0.044 * -1.0472;}
 std::unique_ptr<IO> openarm_=std::make_unique<IO>();
 std::vector<double> pos_states_=std::vector<double>(8,0.123);
 std::vector<double> pos_commands_=std::vector<double>(8,9);
 std::vector<double> vel_commands_=std::vector<double>(8,9), tau_commands_=std::vector<double>(8,9);
 int missing=-1, reads=0;
 bool nan=false;
 CallbackReturn on_activate(const rclcpp_lifecycle::State&);
 CallbackReturn on_deactivate(const rclcpp_lifecycle::State&);
 hardware_interface::return_type write(const rclcpp::Time&, const rclcpp::Duration&);
 void read(rclcpp::Time,rclcpp::Duration) {
  ++reads;
  for(int i=0;i<7;++i) if(i!=missing) ++openarm_->arm.motors[i].count;
  if(hand_ && missing!=7) ++openarm_->gripper.motors[0].count;
  if(nan) pos_states_[0]=std::numeric_limits<double>::quiet_NaN();
 }
};
'''
TESTS = r'''
int main() {
 using R=hardware_interface::CallbackReturn;
 {OpenArm_v10HW h; assert(h.on_activate({})==R::SUCCESS);
  assert((h.openarm_->events==std::vector<std::string>{"enable","recv","recv"}));
  for(int i=0;i<7;++i) {auto p=h.openarm_->arm.sent[i]; assert(p.q==h.pos_states_[i] && p.dq==0 && p.tau==0);}}
 for(int missing: {3,7}) {
  OpenArm_v10HW h; h.missing=missing;
  assert(h.on_activate({})==R::ERROR); assert(h.openarm_->events.empty());
  assert(h.pos_commands_[0]==9); assert(h.reads>1);
 }
 {OpenArm_v10HW h; h.nan=true; assert(h.on_activate({})==R::ERROR); assert(h.openarm_->events.empty());}
 {OpenArm_v10HW h; h.openarm_->arm.motors.pop_back(); assert(h.on_activate({})==R::ERROR); assert(h.openarm_->events.empty());}
 {OpenArm_v10HW h; h.openarm_->gripper.motors.clear(); assert(h.on_activate({})==R::ERROR); assert(h.openarm_->events.empty());}
 {OpenArm_v10HW h; h.hand_=false; h.openarm_->gripper.motors.clear(); assert(h.on_activate({})==R::SUCCESS);}
 {OpenArm_v10HW h; h.write(rclcpp::Time(0),rclcpp::Duration::from_seconds(.01));
  assert(h.openarm_->arm.sent.empty() && h.openarm_->gripper.sent.empty() && h.openarm_->events.empty());}
 {OpenArm_v10HW h; assert(h.on_activate({})==R::SUCCESS); assert(h.on_deactivate({})==R::SUCCESS);
  h.openarm_->arm.sent.clear();h.openarm_->gripper.sent.clear();
  h.write(rclcpp::Time(0),rclcpp::Duration::from_seconds(.01));
  assert(h.openarm_->arm.sent.empty() && h.openarm_->gripper.sent.empty());}
}
'''


def main():
    original = ROOT / 'generated/vendor_new_source_20261022/src'
    changed = []
    for path in original.rglob('*'):
        if path.is_file():
            relative = path.relative_to(original)
            if path.read_bytes() != (WS / 'src' / relative).read_bytes():
                changed.append(str(relative))
    expected = {'openarm_can/include/openarm/damiao_motor/dm_motor.hpp',
                'openarm_can/src/openarm/damiao_motor/dm_motor.cpp',
                'openarm_hardware/src/v10_simple_hardware.cpp',
                'openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp'}
    assert set(changed) == expected, changed
    cpp = 'openarm_hardware/src/v10_simple_hardware.cpp'
    source = (WS / 'src' / cpp).read_text()
    original_text = (original / cpp).read_text()
    start = 'hardware_interface::CallbackReturn OpenArm_v10HW::on_activate('
    end = 'hardware_interface::CallbackReturn OpenArm_v10HW::on_deactivate('
    activation = source[source.index(start):source.index(end)]
    read_start = 'hardware_interface::return_type OpenArm_v10HW::read('
    write_start = 'hardware_interface::return_type OpenArm_v10HW::write('
    zero_start = 'void OpenArm_v10HW::return_to_zero()'
    deactivate = source[source.index(end):source.index(read_start)]
    write = source[source.index(write_start):source.index(zero_start)]
    assert source[source.index(read_start):source.index(write_start)] == original_text[original_text.index(read_start):original_text.index(write_start)]
    assert write[write.index('  // Control arm motors'): ] == original_text[original_text.index(write_start):original_text.index(zero_start)][original_text[original_text.index(write_start):original_text.index(zero_start)].index('  // Control arm motors'):]
    cache = (WS / 'build/openarm_hardware/CMakeCache.txt').read_text()
    assert 'OpenArmCAN_DIR:PATH=' + str(WS / 'install/openarm_can/lib/cmake/OpenArmCAN') in cache
    test = WS / 'activation_fake_io.cpp'
    test.write_text(PREAMBLE + activation + deactivate + write + TESTS)
    binary = WS / 'activation_fake_io'
    subprocess.run(['g++', '-std=c++17', '-pthread', str(test), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=10)
    library = WS / 'install/openarm_hardware/lib/libopenarm_hardware.so'
    result = {'fake_io_cases_passed': 9, 'modified_source_files': changed,
              'normal_active_write_body_unchanged': True, 'inactive_write_blocked': True, 'same_workspace_sdk': True,
              'library_sha256': hashlib.sha256(library.read_bytes()).hexdigest(),
              'hardware_tested': False,
              'limitation': 'Fake IO validates activation decisions, not CAN delivery, queued frame age, enable transients or support torque.'}
    with (WS / (sys.argv[1] if len(sys.argv) > 1 else 'VERIFICATION.json')).open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
