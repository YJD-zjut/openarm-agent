#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>

#include <openarm/damiao_motor/dm_motor_control.hpp>

using namespace openarm::damiao_motor;

int main() {
    const Motor v8(MotorType::DM4340, 3, 0x13);
    const Motor v10(MotorType::DM4340_48V, 3, 0x13);
    for (double velocity : {-2.0, 0.0, 2.0}) {
        const MITParam command{60.0, 2.0, 0.4, velocity, 1.0};
        const auto a = CanPacketEncoder::create_mit_control_command(v8, command).data;
        const auto b = CanPacketEncoder::create_mit_control_command(v10, command).data;
        assert(a.size() == 8 && b.size() == 8);
        assert(a[0] == b[0] && a[1] == b[1]);
        assert((a[3] & 0x0f) == (b[3] & 0x0f));
        for (int i = 4; i < 8; ++i) assert(a[i] == b[i]);
        const int a_velocity = (a[2] << 4) | (a[3] >> 4);
        const int b_velocity = (b[2] << 4) | (b[3] >> 4);
        assert((velocity == 0.0) == (a_velocity == b_velocity));
        const double motor_velocity = b_velocity * 20.0 / 4095.0 - 10.0;
        const double wrong_motor_velocity = a_velocity * 20.0 / 4095.0 - 10.0;
        assert(std::abs(motor_velocity - velocity) < 0.005);
        if (velocity != 0.0) assert(std::abs(wrong_motor_velocity - 1.25 * velocity) < 0.005);
        std::vector<uint8_t> feedback{0x13, 0x80, 0x00,
                                     static_cast<uint8_t>(b_velocity >> 4),
                                     static_cast<uint8_t>((b_velocity & 15) << 4 | 8),
                                     0, 25, 25};
        const auto decoded8 = CanPacketDecoder::parse_motor_state_data(v8, feedback);
        const auto decoded10 = CanPacketDecoder::parse_motor_state_data(v10, feedback);
        assert(decoded8.valid && decoded10.valid);
        assert(decoded8.position == decoded10.position && decoded8.torque == decoded10.torque);
        assert(std::abs(decoded10.velocity - velocity) < 0.005);
        assert(std::abs(decoded8.velocity - 0.8 * decoded10.velocity) < 1e-9);
        std::cout << "requested=" << velocity << " code8=" << a_velocity
                  << " code10=" << b_velocity << " decoded8=" << decoded8.velocity
                  << " decoded10=" << decoded10.velocity << '\n';
    }
}
