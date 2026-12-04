#include <openarm/damiao_motor/dm_motor_control.hpp>
#include <iomanip>
#include <iostream>
#include <string>
using namespace openarm::damiao_motor;
int main(){char kind;int j;while(std::cin>>kind>>j){auto type=j<=2?MotorType::DM8009:j<=4?MotorType::DM4340_48V:MotorType::DM4310;Motor motor(type,j,16+j);
 if(kind=='F'){std::string hex;std::cin>>hex;std::vector<uint8_t> data;for(size_t i=0;i<hex.size();i+=2)data.push_back(std::stoul(hex.substr(i,2),nullptr,16));auto s=CanPacketDecoder::parse_motor_state_data(motor,data);std::cout<<std::setprecision(17)<<s.position<<' '<<s.velocity<<' '<<s.torque<<' '<<s.t_mos<<' '<<s.t_rotor<<'\n';}
 else if(kind=='C'){MITParam p;std::cin>>p.kp>>p.kd>>p.q>>p.dq>>p.tau;auto c=CanPacketEncoder::create_mit_control_command(motor,p);for(auto b:c.data)std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<(int)b;std::cout<<std::dec<<'\n';}
 else return 2;
}}
