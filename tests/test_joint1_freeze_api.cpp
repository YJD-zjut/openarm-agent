#include "openarm_hardware/position_integral.hpp"
#include "offline_j1_freeze.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>

void require(bool value) {
  if (!value) throw std::runtime_error("J1 freeze API regression");
}

int main() {
  using Model = openarm_hardware::PositionIntegral;
  using Joints = Model::Joints;
  for (double sign : {1.,-1.}) {
    Model actual,baseline;
    OfflineJ1Freeze expected;
    Joints target{},q{},last{};
    target.fill(sign*.01);
    for (int i=0;i<500;++i) {
      last = actual.update(target,q,.01,true,true);
      require(last == baseline.update(target,q,.01,true,true));
      require(last == expected.update(target,q,.01,true,true));
    }
    actual.set_joint1_integral_frozen(true);
    expected.freeze(true);
    q[0] = target[0]+sign*.01;
    const double retained = last[0];
    for (int i=0;i<1000;++i) {
      last = actual.update(target,q,.01,true,true);
      require(last == expected.update(target,q,.01,true,true));
      require(last[0] == retained);
    }
    require(actual.update(target,q,.01,true,false) == last);
    require(actual.update(target,q,1.,true,true) == last);
    auto bad = q;
    bad[3] = std::numeric_limits<double>::quiet_NaN();
    require(actual.update(target,bad,.01,true,true) == last);
    target[0] += sign*.001;
    last = actual.update(target,q,.01,true,true);
    expected.update(target,q,.01,true,true);
    actual.set_joint1_integral_frozen(false);
    expected.freeze(false);
    auto resumed = actual.update(target,q,.01,true,true);
    require(resumed == expected.update(target,q,.01,true,true));
    require(std::abs(resumed[0]-retained) <= .004+1e-12);
  }
  std::cout << "PASS: default parity, exact model parity, retained support, stale inputs, bounded resume\n";
  std::cout << "No hardware integration or deployment; physical stability unverified\n";
}
