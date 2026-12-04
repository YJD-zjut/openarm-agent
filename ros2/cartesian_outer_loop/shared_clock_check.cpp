#include "shared_clock.hpp"
#include <iostream>
#include <iomanip>
int main(){
 cart::SharedClock clock;clock.initial=cart::Q::Zero();cart::Q goal=cart::Q::Constant(.08);
 clock.motions={{1.,5.,clock.initial,goal,true}};cart::J jac=cart::J::Zero();jac.row(0).setConstant(.4);
 std::cout<<std::setprecision(17);
 for(int i=0;i<600;++i){double t=i*.02;cart::Q actual=cart::Q::Constant(t<4?0.:std::min(.08,(t-4)*.04));cart::Q wire=cart::Q::Constant(std::clamp((t-1)*.02,0.,.08));
  clock.advance(actual,wire,jac,.02,12.);auto q=clock.sample(clock.tau);auto v=clock.velocity(clock.tau);
  if(clock.rate<.35-1e-12||clock.rate>1||!q.allFinite()||!v.allFinite())return 1;
  std::cout<<clock.tau<<','<<clock.rate<<','<<clock.impact<<','<<q[0]<<','<<v[0]<<'\n';
 }
}
