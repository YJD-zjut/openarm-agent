#include <algorithm>
#include <cassert>
#include <iostream>
#include <openarm/damiao_motor/dm_motor_control.hpp>

// Pure encoding only: no socket, motor enable, or hardware plugin.
int main() {
  using namespace openarm::damiao_motor;
  Motor motor(MotorType::DM4340_48V, 4, 20);
  const auto encode = [&](double q) {
    return CanPacketEncoder::create_mit_control_command(
        motor, MITParam{58.08, 1.8, q, 0, 3.28}).data;
  };
  unsigned boundary_mismatches = 0;
  for (unsigned code = 0; code < 65536; ++code) {
    const double decoded = code * 25.0 / 65535 - 12.5;
    const double interior = std::min((code + .5) * 25.0 / 65535 - 12.5, 12.5);
    const auto boundary = encode(decoded), stable = encode(interior);
    const unsigned observed = (boundary[0] << 8) | boundary[1];
    boundary_mismatches += observed != code;
    assert(observed == code || observed + 1 == code);
    assert(((stable[0] << 8) | stable[1]) == static_cast<int>(code));
    for (unsigned i = 2; i < 8; ++i) assert(boundary[i] == stable[i]);
  }
  std::cout << "tested_codes=65536\nboundary_mismatches=" << boundary_mismatches
            << "\ninterior_mismatches=0\nother_fields_unchanged=true\n";
}
