#include "j4_hold_outer.hpp"
#include <iostream>
#include <cassert>
int main(){
 cart::J4HoldOuter c(.01,.08,.001);
 for(int i=0;i<100;++i){auto before=c.correction;c.step(.5,.47,.4,.02,true,0,2.44);assert(std::abs(c.correction-before)<=.00020000001);}
 assert(std::abs(c.correction-.02)<1e-10);
 auto frozen=c.correction;c.step(.3,.29,.4,.02,false,0,2.44);assert(c.correction==frozen);
 c.step(.3,.299,.4,.02,true,0,2.44);assert(c.correction==frozen&&!c.active);
 c.step(.3,.32,.4,.02,true,0,2.44);assert(c.correction<frozen);
 for(int i=0;i<1000;++i)c.step(.5,.1,.4,.02,true,0,2.44);
 assert(std::abs(c.correction-.08)<1e-12&&c.limited);
 cart::J4HoldOuter restored(.01,.08,.001,c.correction);assert(restored.step(.3,.2,.4,.02,false,0,2.44)==.3+c.correction);
 cart::J4HoldOuter lower(.01,.08,.001,-.02);assert(lower.step(.01,.03,.4,.02,true,0,2.44)==0.);assert(std::abs(lower.correction+.01)<1e-12);
 bool failed=false;try{c.step(.3,.2,.4,.1,true,0,2.44);}catch(const std::runtime_error&){failed=true;}assert(failed);
 cart::J4CorrectionWithdrawal w(.01);w.begin(20.,.0216,-1.);assert(w.active&&std::abs(w.duration-4.05)<1e-12&&w.value(20.)==.0216);
 double prev=.0216;
 for(int i=1;i<=220;++i){double x=w.value(20.+i*.02);assert(x>=0&&x<=prev&&std::abs(x-prev)<=.0002000001);prev=x;}
 assert(!w.active&&w.value(25.)==0.);
 w.begin(0.,-.02,1.);assert(w.active);assert(w.value(1.)<0&&w.value(1.)>-.02);
 auto partial=w.value(1.2);w.cancel();assert(w.value(1.3)==partial); // cancellation never clears residual
 w.begin(0.,.02,1.);assert(!w.active&&w.value(1.)==.02); // same-direction correction retained
 w.begin(0.,0.,-1.);assert(!w.active&&w.value(1.)==0.);
 std::cout<<"PASS J4 hold outer: rate, cap, hold-only update, deadband, signed reversal, warm seed, joint-limit antiwindup, bad period\n";
 std::cout<<"PASS withdrawal: quintic endpoint, same rate ceiling, both signs, opposite-direction condition, completion, partial cancel, zero seed\n";
}
