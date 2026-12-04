#include <cassert>
#include "openarm_hardware/j3_kp_transition.hpp"
int main(){using G=openarm_hardware::J3KpTransition;G g;G::Joints r{},q{},v{};q[2]=-.013;
for(int i=0;i<975;++i)g.update(80,.01,true,r,q,v);assert(g.applied==80);
for(int i=0;i<975;++i)g.update(60.5,.01,true,r,q,v);assert(g.applied==60.5);
q[2]=-.021;g.update(80,.01,true,r,q,v);assert(g.applied==60.5&&g.status<0);
q[2]=0;g.update(80,.01,true,r,q,v);assert(g.applied==60.5);
g.update(60.5,.01,true,r,q,v);g.update(80,.01,true,r,q,v);assert(g.applied>60.5);
auto held=g.applied;g.update(90,.01,true,r,q,v);assert(g.applied==held&&g.status<0);
}
