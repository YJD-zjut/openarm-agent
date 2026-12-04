#include "openarm_hardware/position_integral.hpp"
#include <iostream>
#include <stdexcept>

using openarm_hardware::PositionIntegral;
void require(bool value) {
  if (!value) throw std::runtime_error("joint1 opt-in regression");
}

int main() {
  for (double sign : {1., -1.}) {
    PositionIntegral original, candidate;
    candidate.set_joint1_reverse_unwind(true);
    PositionIntegral::Joints target{}, actual{}, previous{};
    target.fill(sign*.01);
    original.update(target,actual,.01,true,true);
    candidate.update(target,actual,.01,true,true);
    for (int step=0;step<1000;++step) {
      auto a=original.update(target,actual,.01,true,true);
      auto b=candidate.update(target,actual,.01,true,true);
      require(a==b);
      previous=b;
    }
    actual=target;
    for (int step=0;step<100;++step)
      require(candidate.update(target,actual,.01,true,true)==previous);
    // Flag changes are bumpless for the helper's torque state.
    candidate.set_joint1_reverse_unwind(false);
    require(candidate.update(target,actual,.01,true,true)==previous);
    candidate.set_joint1_reverse_unwind(true);
    actual[0]+=sign*.003;
    actual[2]+=sign*.003;
    for (int step=0;step<350;++step) {
      auto a=original.update(target,actual,.01,true,true);
      auto b=candidate.update(target,actual,.01,true,true);
      require(std::abs(b[0]-previous[0]) <= candidate.slew[0]*.01+1e-12);
      require(std::abs(b[0]) <= candidate.limits[0]);
      for (int j=1;j<7;++j) require(a[j]==b[j]);
      previous=b;
    }
    require(sign*previous[0] <= 0);
    require(sign*original.update(target,actual,.01,true,true)[0] > 0.9);
    require(candidate.update(target,actual,.01,true,false)==previous);
    require(candidate.update(target,actual,1.,true,true)==previous);
  }
  std::cout << "joint1-only opt-in, bounds, support retention and freshness checks passed\n";
}
