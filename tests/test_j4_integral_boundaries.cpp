// Offline characterization of the existing helper, not a physical plant test.
#include "openarm_hardware/position_integral.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using openarm_hardware::PositionIntegral;

void require(bool condition) {
  if (!condition) throw std::runtime_error("J4 integral boundary mismatch");
}

int main() {
  constexpr size_t j4 = 3;
  PositionIntegral controller;
  PositionIntegral::Joints target{}, actual{}, torque{};
  target[j4] = .01;
  controller.update(target, actual, .01, true, true);
  for (int i = 0; i < 2000; ++i)
    torque = controller.update(target, actual, .01, true, true);
  require(std::abs(torque[j4] - 1.5) < 1e-12);

  // Matching the currently observed small negative error retains old support.
  actual[j4] = target[j4] + .0011444266422522;
  for (int i = 0; i < 1500; ++i)
    torque = controller.update(target, actual, .01, true, true);
  require(std::abs(torque[j4] - 1.5) < 1e-12);

  PositionIntegral fresh;
  fresh.update(target, actual, .01, true, true);
  for (int i = 0; i < 1500; ++i)
    torque = fresh.update(target, actual, .01, true, true);
  require(torque[j4] == 0.);

  // A recorded-scale negative error unwinds existing positive support slowly.
  // Its initial +1.5 Nm is a hypothetical bound, not historical telemetry.
  actual[j4] = target[j4] + .007261424933031613;
  const auto before = controller.update(target, actual, .01, true, true);
  require(before[j4] > 0. && before[j4] < 1.5);
  for (int i = 1; i < 1500; ++i)
    torque = controller.update(target, actual, .01, true, true);
  const double expected = 1.5 - 12. * .007261424933031613 * 15.;
  require(std::abs(torque[j4] - expected) < 1e-10);
  require(torque[j4] > 0.);
  std::cout << "current_error_deadband_preserves_initial_integral=true\n"
            << "hypothetical_positive_integral_after_15s_nm=" << torque[j4]
            << "\nNo initial historical integral or real plant inferred.\n";
}
