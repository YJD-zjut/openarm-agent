#include "openarm_hardware/position_integral.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>

// Recorded-input replay, not an identified mechanical plant or actuator.
int main() {
  using openarm_hardware::PositionIntegral;
  double initial, stamp, target_value, actual_value;
  if (!(std::cin >> initial) || !std::isfinite(initial) || std::abs(initial) > 1.5)
    return 2;
  if (!(std::cin >> stamp >> target_value >> actual_value)) return 2;
  PositionIntegral integral;
  PositionIntegral::Joints target{}, actual{}, torque{};
  target[3] = target_value;
  actual[3] = target_value-std::copysign(.01, initial);
  integral.update(target, actual, .01, true, true);
  // Construct the known starting torque through the public update API.
  // This artificial preload is not an inference about prior robot motion.
  double remaining = std::abs(initial);
  while (remaining > 1e-12) {
    const double dt = std::min(.01, remaining/.12);
    torque = integral.update(target, actual, dt, true, true);
    remaining = std::abs(initial)-std::abs(torque[3]);
  }
  double previous = stamp;
  std::cout << std::setprecision(17) << stamp << ' ' << torque[3] << '\n';
  while (std::cin >> stamp >> target_value >> actual_value) {
    if (!std::isfinite(stamp+target_value+actual_value) || stamp <= previous) return 2;
    target[3] = target_value;
    actual[3] = actual_value;
    torque = integral.update(target, actual, stamp-previous, true, true);
    std::cout << stamp << ' ' << torque[3] << '\n';
    previous = stamp;
  }
  return std::cin.eof() ? 0 : 2;
}
