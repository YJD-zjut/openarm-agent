#include "offline_j1_freeze.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>

void require(bool value) {
  if (!value) throw std::runtime_error("offline J1 freeze regression");
}

int main() {
  using Joints = OfflineJ1Freeze::Joints;
  for (double sign : {1.,-1.}) {
    OfflineJ1Freeze candidate;
    openarm_hardware::PositionIntegral original;
    Joints target{},actual{},last{};
    target.fill(sign*.01);
    for (int i=0;i<500;++i) {
      last = candidate.update(target,actual,.01,true,true);
      require(last == original.update(target,actual,.01,true,true));
    }
    const double retained = last[0];
    require(sign*retained > 0.);
    candidate.freeze(true);
    actual[0] = target[0]+sign*.01;
    for (int i=0;i<1000;++i) {
      auto next = candidate.update(target,actual,.01,true,true);
      auto base = original.update(target,actual,.01,true,true);
      require(next[0] == retained);
      for (int j=1;j<7;++j) require(next[j] == base[j]);
      last = next;
    }
    require(candidate.update(target,actual,.01,true,false) == last);
    require(candidate.update(target,actual,1.,true,true) == last);
    auto bad = target;
    bad[0] = std::numeric_limits<double>::quiet_NaN();
    require(candidate.update(bad,actual,.01,true,true) == last);
    // Frozen target movement must not create a deferred accumulation burst.
    target[0] += sign*.001;
    require(candidate.update(target,actual,.01,true,true)[0] == retained);
    candidate.freeze(false);
    auto resumed = candidate.update(target,actual,.01,true,true);
    require(std::abs(resumed[0]-retained) <= .004+1e-12);
    require(std::abs(resumed[0]) <= 1.5);
  }
  std::cout << "PASS: default equivalence, retained torque, other joints, invalid data, bounded resume\n";
  std::cout << "Offline only: frozen torque can remain wrong; physical stability not established\n";
}
