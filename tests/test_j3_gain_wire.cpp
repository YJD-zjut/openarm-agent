// Pure SDK packet construction: no socket transport is linked or opened.
#include <cassert>
#include "openarm/damiao_motor/dm_motor.hpp"
#include "openarm/damiao_motor/dm_motor_control.hpp"
#include "openarm_hardware/j3_kp_transition.hpp"
int main() {
  using namespace openarm::damiao_motor;
  openarm_hardware::J3KpTransition gate;
  openarm_hardware::J3KpTransition::Joints q{}, velocity{};
  for(int i=0;i<7;++i) q[i]=.2+.02*i;
  const double gains[]={66,66,60.5,58.08,13.2,20,13.2};
  const double damping[]={2.8,2.6,2,1.8,.8,.7,.6};
  for(int step=0;step<=975;++step) {
    if(step) gate.update(80,.01,true,q,q,velocity);
    for(int i=0;i<7;++i) {
      const auto type=i<2?MotorType::DM8009:i<4?MotorType::DM4340:MotorType::DM4310;
      Motor motor(type,i+1,i+17);
      const auto base=CanPacketEncoder::create_mit_control_command(motor,{gains[i],damping[i],q[i],0.,.1*i});
      const double gain=i==2?gate.applied:gains[i];
      const auto changed=CanPacketEncoder::create_mit_control_command(motor,{gain,damping[i],q[i],0.,.1*i});
      for(int byte=0;byte<8;++byte) {
        if(i==2 && byte==3) assert((base.data[3]&0xf0)==(changed.data[3]&0xf0));
        else if(i!=2 || byte!=4) assert(base.data[byte]==changed.data[byte]);
      }
      if(i==2) {
        const int code=((changed.data[3]&15)<<8)|changed.data[4];
        assert(code>=495 && code<=655);
        if(step==0) assert(code==495);
        if(step==975) assert(code==655);
      }
    }
  }
}
