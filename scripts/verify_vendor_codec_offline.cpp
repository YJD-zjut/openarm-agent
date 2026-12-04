#include <cassert>
#include <cmath>
#include <iostream>
#include <openarm/damiao_motor/dm_motor_control.hpp>

// Pure codec check: no OpenArm, CAN socket, or hardware plugin is instantiated.
int main() {
  using namespace openarm::damiao_motor;
  Motor m8(MotorType::DM4340, 4, 20);
  Motor m10(MotorType::DM4340_48V, 4, 20);
  const auto encode = [](const Motor& motor, double velocity) {
    return CanPacketEncoder::create_mit_control_command(
        motor, MITParam{20, 0.4, 0.1169, velocity, 0}).data;
  };
  assert(encode(m8, 0) == encode(m10, 0));
  const auto a = encode(m8, 1), b = encode(m10, 1);
  assert(a[0] == b[0] && a[1] == b[1]);
  assert((a[3] & 15) == (b[3] & 15));
  for (int i = 4; i < 8; ++i) assert(a[i] == b[i]);
  const int code8 = (a[2] << 4) | (a[3] >> 4);
  const int code10 = (b[2] << 4) | (b[3] >> 4);
  const std::vector<uint8_t> feedback{4, 0x80, 0, 0x90, 0x07, 0xff, 25, 25};
  const auto s8 = CanPacketDecoder::parse_motor_state_data(m8, feedback);
  const auto s10 = CanPacketDecoder::parse_motor_state_data(m10, feedback);
  assert(s8.valid && s10.valid);
  assert(s8.position == s10.position && s8.torque == s10.torque);
  assert(std::abs(s8.velocity / s10.velocity - 0.8) < 1e-12);
  std::cout << "zero_velocity_packets_identical=true\n"
            << "position_torque_gain_fields_identical=true\n"
            << "velocity_feedback_ratio_8_to_10=" << s8.velocity / s10.velocity << '\n'
            << "command_1rad_s_decoded_with_firmware_vmax10_from_host8="
            << code8 * 20.0 / 4095 - 10 << '\n'
            << "command_1rad_s_decoded_with_firmware_vmax10_from_host10="
            << code10 * 20.0 / 4095 - 10 << '\n';
}
