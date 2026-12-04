#include "openarm/damiao_motor/dm_motor.hpp"
#include "openarm/damiao_motor/dm_motor_control.hpp"
#include "openarm/damiao_motor/dm_motor_constants.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace openarm::damiao_motor;
void require(bool value) {
  if (!value) throw std::runtime_error("velocity codec regression");
}

int main() {
  const auto old_type=MotorType::DM4340;
  const auto selected=MotorType::DM4340_48V;
  auto old_limits=MOTOR_LIMIT_PARAMS[static_cast<int>(old_type)];
  auto limits=MOTOR_LIMIT_PARAMS[static_cast<int>(selected)];
  require(old_limits.pMax==limits.pMax && old_limits.tMax==limits.tMax);
  require(old_limits.vMax==8 && limits.vMax==10);
  for (double velocity : {-5.,-1.,0.,1.,5.}) {
    MITParam command{62.,2.3,.4,velocity,1.};
    Motor motor(selected,3,0x13);
    Motor old_motor(old_type,3,0x13);
    auto data=CanPacketEncoder::create_mit_control_command(motor,command).data;
    auto old_data=CanPacketEncoder::create_mit_control_command(old_motor,command).data;
    unsigned raw=(data[2]<<4)|(data[3]>>4);
    const double firmware_velocity=raw*20./4095.-10.;
    require(std::abs(firmware_velocity-velocity)<=20./4095.+1e-10);
    require(data[0]==old_data[0] && data[1]==old_data[1]);
    require((data[3]&15)==(old_data[3]&15));
    for (int i=4;i<8;++i) require(data[i]==old_data[i]);
    // Simulate a firmware reply using the measured VMAX=10 encoding.
    std::vector<uint8_t> reply{3,0,0,static_cast<uint8_t>(raw>>4),
                              static_cast<uint8_t>((raw&15)<<4),0,30,30};
    auto state=CanPacketDecoder::parse_motor_state_data(motor,reply);
    require(state.valid && std::abs(state.velocity-velocity)<=20./4095.+1e-10);
  }
  std::cout << "VMAX=10 encode/decode checks passed; position/torque bytes unchanged\n";
}
