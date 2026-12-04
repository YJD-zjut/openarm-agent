#include "openarm/damiao_motor/dm_motor.hpp"
#include "openarm/damiao_motor/dm_motor_control.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>

// Offline stdin/stdout codec fixture. Does not link any CAN/socket transport.
int main() {
  using namespace openarm::damiao_motor;
  int joint;
  double kp, kd, q, dq, tau;
  std::cout << std::setprecision(17);
  while (std::cin >> joint >> kp >> kd >> q >> dq >> tau) {
    if (joint < 1 || joint > 7 || !std::isfinite(kp + kd + q + dq + tau)) return 2;
    const auto type = joint <= 2 ? MotorType::DM8009 :
        joint <= 4 ? MotorType::DM4340_48V : MotorType::DM4310;
    Motor motor(type, joint, joint + 0x10);
    const auto packet = CanPacketEncoder::create_mit_control_command(
        motor, MITParam{kp, kd, q, dq, tau});
    const auto& b = packet.data;
    const auto limits = MOTOR_LIMIT_PARAMS[static_cast<int>(type)];
    const unsigned p = (unsigned(b[0]) << 8) | b[1];
    const unsigned v = (unsigned(b[2]) << 4) | (b[3] >> 4);
    const unsigned k = (unsigned(b[3] & 15) << 8) | b[4];
    const unsigned d = (unsigned(b[5]) << 4) | (b[6] >> 4);
    const unsigned t = (unsigned(b[6] & 15) << 8) | b[7];
    std::cout << "{\"joint\":" << joint << ",\"position_code\":" << p
      << ",\"q\":" << p * (2 * limits.pMax) / 65535. - limits.pMax
      << ",\"dq\":" << v * (2 * limits.vMax) / 4095. - limits.vMax
      << ",\"kp\":" << k * 500. / 4095.
      << ",\"kd\":" << d * 5. / 4095.
      << ",\"tau\":" << t * (2 * limits.tMax) / 4095. - limits.tMax
      << "}\n";
  }
  return std::cin.eof() ? 0 : 2;
}
