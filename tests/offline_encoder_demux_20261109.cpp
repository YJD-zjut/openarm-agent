#include <openarm/damiao_motor/dm_motor_device.hpp>
#include <cassert>
#include <cstring>
#include <iostream>
#include <thread>
using namespace openarm::damiao_motor;
int main() {
    size_t replayed = 0;
    int j; std::string hex;
    while (std::cin >> j >> hex) {
        const bool parameter = j < 0; j = std::abs(j);
        auto type = j <= 2 ? MotorType::DM8009 : j <= 4 ? MotorType::DM4340_48V : MotorType::DM4310;
        Motor m(type,j,16+j);
        DMCANDevice device(m,CAN_SFF_MASK,true);
        canfd_frame f{}; f.can_id=16+j; f.len=8;
        for (int i=0;i<8;i++) f.data[i]=std::stoul(hex.substr(i*2,2),nullptr,16);
        if (parameter) {
            assert(device.expect_encoder_reply(f.data[3],std::chrono::milliseconds(100)));
            device.callback(f); auto reply=device.take_encoder_reply();
            auto value=CanPacketDecoder::parse_motor_param_data({f.data,f.data+8});
            assert(reply && reply->value==value.value);
            assert(m.get_state_update_time()==std::chrono::steady_clock::time_point{});
            continue;
        }
        auto original=CanPacketDecoder::parse_motor_state_data(m, {f.data,f.data+8});
        device.callback(f);
        assert(m.get_position()==original.position && m.get_velocity()==original.velocity && m.get_torque()==original.torque);
        assert(m.get_state_update_time()!=std::chrono::steady_clock::time_point{});
        replayed++;
    }
    for (bool fd : {false,true}) {
        Motor m(MotorType::DM8009,1,17); DMCANDevice device(m,CAN_SFF_MASK,fd);
        auto feed=[&](std::initializer_list<unsigned char> data,int id=17) {
            canfd_frame f{}; f.can_id=id; f.len=8; std::copy(data.begin(),data.end(),f.data);
            if(fd) device.callback(f); else {can_frame c{};c.can_id=id;c.can_dlc=8;std::memcpy(c.data,f.data,8);device.callback(c);}
        };
        // A legitimate enabled state with position low byte 0x33 is retained.
        feed({0x11,0x80,0x33,0x7f,0xf8,0,30,30});
        const auto stamp=m.get_state_update_time(); const auto q=m.get_position();
        assert(q>0 && stamp!=std::chrono::steady_clock::time_point{});
        assert(!device.expect_encoder_reply(22,std::chrono::milliseconds(100)));
        assert(device.expect_encoder_reply(80,std::chrono::milliseconds(100)));
        assert(!device.expect_encoder_reply(81,std::chrono::milliseconds(100)));
        feed({1,0,0x33,81,0,0,0x80,0x3e}); // wrong RID
        assert(!device.take_encoder_reply());
        feed({1,0,0x33,80,0,0,0x80,0x3e},18); // wrong CAN ID
        assert(!device.take_encoder_reply());
        feed({1,0,0x33,80,0,0,0x80,0x3e});
        auto reply=device.take_encoder_reply(); assert(reply && reply->value==0.25 && reply->rid==80);
        assert(m.get_position()==q && m.get_state_update_time()==stamp);
        feed({1,0,0x33,80,0,0,0x80,0x3e}); // unsolicited/duplicate
        feed({1,0,0x55,80,0,0,0x80,0x3e}); // write acknowledgement excluded
        assert(!device.take_encoder_reply() && m.get_state_update_time()==stamp);
        assert(device.expect_encoder_reply(80,std::chrono::milliseconds(100)));
        feed({1,0,0x33,80,0,0,0xc0,0x7f}); // NaN
        assert(!device.take_encoder_reply() && m.get_state_update_time()==stamp);
        feed({1,0,0x33,80,0,0,0x80,0x3e});
        assert(device.take_encoder_reply());
        assert(device.expect_encoder_reply(81,std::chrono::milliseconds(1)));
        std::this_thread::sleep_for(std::chrono::milliseconds(3));
        feed({1,0,0x33,81,0,0,0x80,0x3e}); // expired
        assert(!device.take_encoder_reply() && m.get_state_update_time()==stamp);
        // Expiry latches the session: no automatic retry/rearm.
        assert(!device.expect_encoder_reply(81,std::chrono::milliseconds(100)));
        feed({0x11,0x80,0x34,0x7f,0xf8,0,30,30});
        assert(m.get_position()!=q && m.get_state_update_time()>stamp);
    }
    std::cout << "normal_feedback_exact_replay=" << replayed << " classic_fd_mixed_reply_checks=PASS\n";
}
