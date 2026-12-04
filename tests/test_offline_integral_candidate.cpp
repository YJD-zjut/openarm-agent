#include <stdexcept>
#include <limits>
#include <iostream>
#include "offline_integral_candidate.hpp"

void require(bool value) {
  if (!value) throw std::runtime_error("offline candidate check failed");
}

int main() {
  using Joints = OfflineIntegralCandidate::Joints;
  for (double sign : {1., -1.}) {
    OfflineIntegralCandidate candidate;
    openarm_hardware::PositionIntegral bounds;
    Joints target{}, actual{}, previous{};
    target[0] = sign * .01;
    candidate.update(target, actual, .01, true, true);
    for (int i = 0; i < 1000; ++i)
      previous = candidate.update(target, actual, .01, true, true);
    const double support = previous[0];
    require(sign * support > 1.);
    actual = target;
    for (int i = 0; i < 500; ++i)
      require(candidate.update(target, actual, .01, true, true) == previous);
    actual[0] = target[0] + sign * .003;
    int steps = 0;
    while (sign * previous[0] > 1e-10 && steps < 1000) {
      auto next = candidate.update(target, actual, .01, true, true);
      require(std::abs(next[0] - previous[0]) <= bounds.slew[0] * .01 + 1e-12);
      require(std::abs(next[0]) <= bounds.limits[0]);
      previous = next;
      ++steps;
    }
    require(steps < 400 && steps >= 300);
    require(std::abs(previous[0]) < 1e-10);
    std::cout << "sign=" << sign << " zero_crossing_sec=" << steps * .01 << '\n';
    require(candidate.update(target, actual, .01, true, false) == previous);
    require(candidate.update(target, actual, 1., true, true) == previous);
    auto bad = target;
    bad[1] = std::numeric_limits<double>::quiet_NaN();
    require(candidate.update(bad, actual, .01, true, true) == previous);
    require(candidate.update(target, actual, .01, false, true) == Joints{});
  }
  std::cout << "Offline only; physical stability and safe load transfer NOT established\n";
}
