#include "offline_j4_reversal_candidate.hpp"
#include <iomanip>
#include <iostream>

int main() {
  double initial, stamp, target, actual;
  if (!(std::cin >> initial)) return 2;
  OfflineJ4ReversalCandidate original(initial), candidate(initial);
  bool first = true;
  double previous = 0;
  std::cout << std::setprecision(17);
  while (std::cin >> stamp >> target >> actual) {
    if (!std::isfinite(stamp+target+actual) || (!first && stamp <= previous)) return 2;
    const double dt = first ? .01 : stamp-previous;
    std::cout << stamp << ' ' << original.step(target, actual, dt, true)
              << ' ' << candidate.step(target, actual, dt, true, true) << '\n';
    previous = stamp;
    first = false;
  }
  return !first && std::cin.eof() ? 0 : 2;
}
