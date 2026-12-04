#include <cassert>
#include <cmath>
#include <limits>
#include "openarm_hardware/j2_kp_transition.hpp"
using Gate = openarm_hardware::J2KpTransition;

int main() {
  Gate::Joints reference{}, actual{}, velocity{};
  actual[1] = -.013;
  Gate g;
  for (int i=0;i<200;++i) g.update(66,.01,true,reference,actual,velocity);
  assert(g.applied==66);
  for (int i=0;i<699;++i) g.update(80,.01,true,reference,actual,velocity);
  assert(g.applied<80 && g.applied>79.9);
  g.update(80,.01,true,reference,actual,velocity); assert(g.applied==80);
  // Rollback changes just the requested gain, never the caller's positions.
  for (int i=0;i<700;++i) g.update(66,.01,true,reference,actual,velocity);
  assert(g.applied==66 && actual[1]==-.013 && reference[1]==0);

  g.update(80,.01,false,reference,actual,velocity);
  assert(g.applied==66 && g.status==-2);
  for(int i=0;i<100;++i) g.update(80,.01,true,reference,actual,velocity);
  assert(g.applied==66); // no automatic resumption after interlock
  g.update(66,.01,true,reference,actual,velocity);
  g.update(80,.01,true,reference,actual,velocity); assert(g.applied>66);
  double retained=g.applied;
  reference[0]=.0001; g.update(80,.01,true,reference,actual,velocity);
  assert(g.applied==retained && g.status==-2);
  reference[0]=0; g.update(80,.01,true,reference,actual,velocity);
  assert(g.applied==retained);
  g.update(66,.01,true,reference,actual,velocity);
  g.update(90,.01,true,reference,actual,velocity); assert(g.status==-1);
  g.update(std::numeric_limits<double>::quiet_NaN(),.01,true,reference,actual,velocity);
  assert(std::isfinite(g.applied));

  for(int scenario=0;scenario<6;++scenario) {
    Gate test;
    Gate::Joints q=actual, v=velocity;
    double dt=.01; bool fresh=true;
    if(scenario==0) q[1]=-.021;
    if(scenario==1) v[5]=.051;
    if(scenario==2) q[4]=-.061;
    if(scenario==3) dt=.051;
    if(scenario==4) fresh=false;
    if(scenario==5) q[0]=std::numeric_limits<double>::quiet_NaN();
    test.update(80,dt,fresh,reference,q,v);
    assert(test.applied==66 && test.status==-2);
  }
}
