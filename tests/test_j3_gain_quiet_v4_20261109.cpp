#include "openarm_hardware/j3_kp_transition.hpp"
#include <cassert>
using G=openarm_hardware::J3KpTransition;
int main(){
 G::Joints q{},v{}; G g;
 for(int i=0;i<1000;i++){v[1]=i==200 ? -.054945 : -.010989;g.update(80,.01,true,q,q,v);}
 assert(g.applied==80 && g.status==0);
 for(int i=0;i<1000;i++){v.fill(0.);g.update(60.5,.01,true,q,q,v);}
 assert(g.applied==60.5 && g.status==0);
 G bad_dt;bad_dt.update(80,.06,true,q,q,v);assert(bad_dt.status<0);
 G changed_ref;changed_ref.update(80,.01,true,q,q,v);auto moved=q;moved[0]=.00001;
 changed_ref.update(80,.01,true,moved,q,v);assert(changed_ref.status<0);
 G correction; G::Joints reference{},actual{},velocity{}; reference[2]=.012;
 for(int i=0;i<1000;i++){actual[2]=i*.000004;correction.update(80,.01,true,reference,actual,velocity);}
 assert(correction.applied==80 && correction.status==0);
 for(int scenario=0;scenario<5;scenario++){
  G h;G::Joints a{},w{};
  for(int i=0;i<110;i++){
   if(i>=20){if(scenario==0)w[1]=.06;if(scenario==1)w[1]=.11;if(scenario==2)a[1]=.002;if(scenario==3)a[2]=.03;}
   h.update(80,.01,scenario!=4,q,a,w);
  }
  assert(h.status<0 && h.applied<80);
  double frozen=h.applied;h.update(80,.01,true,q,q,v);assert(h.applied==frozen && h.status<0);
 }
}
