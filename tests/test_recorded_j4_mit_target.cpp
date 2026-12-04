#include "openarm/damiao_motor/dm_motor.hpp"
#include "openarm/damiao_motor/dm_motor_control.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

// Immutable fixture: logs/20261020_codec_discrete_xy_02/discrete_tracking.json.
int main() {
  using namespace openarm::damiao_motor;
  Motor motor(MotorType::DM4340_48V,4,0x14);
  auto encode = [&](double q) {
    return CanPacketEncoder::create_mit_control_command(
        motor,MITParam{60.,2.3,q,0.,0.});
  };
  const double reference = 1.900119711598721;
  const double sent = 1.888862783505206;
  const double ik = 1.8852487558921402;
  auto raw = [&](double q) {
    auto packet = encode(q);
    if (packet.send_can_id != 4 || packet.data.size() != 8)
      throw std::runtime_error("Unexpected packet");
    return int(packet.data[0])*256+packet.data[1];
  };
  const double lsb = 25./65535.;
  const int delta = raw(sent)-raw(reference);
  const int ik_delta = raw(ik)-raw(reference);
  if (std::abs(delta) < 28 || std::abs(delta*lsb-(sent-reference)) > lsb)
    throw std::runtime_error("Recorded target lost in codec");
  for (double q : {reference,sent,ik}) {
    const double decoded = raw(q)*lsb-12.5;
    if (std::abs(decoded-q) > lsb) throw std::runtime_error("Position codec error");
  }
  auto packet = encode(sent);
  const unsigned kp = ((packet.data[3]&15)<<8)|packet.data[4];
  if (std::abs(kp*500./4095.-60.) > 500./4095.)
    throw std::runtime_error("Position gain lost in codec");
  std::cout << "J4 position LSB rad=" << lsb << ", degree=" << lsb*180./std::acos(-1.) << '\n';
  std::cout << "legacy command raw step=" << delta << ", absolute IK raw step=" << ik_delta << '\n';
  std::cout << "PASS: recorded J4 command survives SDK encoding; no socket opened\n";
}
