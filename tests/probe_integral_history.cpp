// Offline characterization of the deployed helper; no ROS or motor access.
#include "openarm_hardware/position_integral.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using openarm_hardware::PositionIntegral;

void require(bool value) {
  if (!value) throw std::runtime_error("integral history regression failed");
}

int main() {
  PositionIntegral controller;
  PositionIntegral::Joints target{}, actual{};
  target[0] = .01;
  controller.update(target, actual, .01, true, true);
  PositionIntegral::Joints torque{};
  for (int i = 0; i < 1000; ++i)
    torque = controller.update(target, actual, .01, true, true);
  const double residual = torque[0];
  require(residual > 1.0 && residual <= controller.limits[0]);

  // Reaching the target does not remove the accumulated support torque.
  actual = target;
  for (int i = 0; i < 500; ++i)
    torque = controller.update(target, actual, .01, true, true);
  require(std::abs(torque[0] - residual) < 1e-12);

  // An overshoot outside the deadband unwinds, but cannot instantly reverse it.
  actual[0] = target[0] + .003;
  torque = controller.update(target, actual, .01, true, true);
  require(torque[0] > 0 && torque[0] < residual);
  int steps = 1;
  while (torque[0] > 0 && steps < 10000) {
    torque = controller.update(target, actual, .01, true, true);
    ++steps;
  }
  require(torque[0] <= 0 && steps < 10000);
  std::cout << "retained_joint1_torque_nm=" << residual
            << " fixed_overshoot_unwind_sec=" << steps * .01 << '\n';
  std::cout << "Characterization only: no identified physical plant or tuning claim\n";
}
