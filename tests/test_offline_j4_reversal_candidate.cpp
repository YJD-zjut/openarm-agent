#include "offline_j4_reversal_candidate.hpp"
#include "openarm_hardware/position_integral.hpp"
#include <iostream>
#include <limits>

void require(bool ok) {
  if (!ok) throw std::runtime_error("J4 candidate contract failed");
}

int main() {
  // Disabled candidate reproduces the existing J4 arithmetic, not a reset.
  openarm_hardware::PositionIntegral existing;
  OfflineJ4ReversalCandidate disabled(0);
  openarm_hardware::PositionIntegral::Joints target{}, actual{};
  for (int i = 0; i < 12000; ++i) {
    target[3] = .002*std::sin(i*.001);
    actual[3] = target[3]-.02*std::sin(i*.007);
    auto original = existing.update(target, actual, .01, true, true);
    require(std::abs(disabled.step(target[3], actual[3], .01, true)-original[3]) < 1e-12);
  }
  for (double sign : {-1., 1.}) {
    OfflineJ4ReversalCandidate candidate(sign*.5369238727);
    double previous = candidate.step(0., sign*.006, .01, true, true);
    require(previous == sign*.5369238727);
    for (int i = 0; i < 200; ++i) {
      const double next = candidate.step(0., sign*.006, .01, true, true);
      require(std::abs(next-previous) <= .4*.01+1e-12);
      require(std::abs(next) <= 1.5);
      previous = next;
    }
    require(sign*previous <= 0); // Recorded-input torque reversal, not a plant result.
    // Cancellation to the measured reference retains torque; no hidden reset.
    const double held = candidate.step(sign*.006, sign*.006, .01, true, true);
    require(held == previous);
    for (int i = 0; i < 100; ++i)
      require(candidate.step(sign*.006, sign*.006, .01, true, true) == held);
    require(candidate.step(0., 1., .01, false, true) == held);
    require(candidate.step(0., 1., 1., true, true) == held);
    require(candidate.step(0., std::numeric_limits<double>::quiet_NaN(), .01, true, true) == held);
    require(candidate.step(sign*.006, sign*.006, .01, true, false) == held);
  }
  // No reverse unloading for error within two position codes.
  OfflineJ4ReversalCandidate quiet(.66);
  for (int i = 0; i < 1000; ++i)
    require(quiet.step(0., 25./65535., .01, true, true) == .66);
  std::cout << "PASS: offline J4 arithmetic, slew, hold, stale and opt-in checks; no motor safety claim\n";
}
