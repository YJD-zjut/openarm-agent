#include "j4_start_ff.hpp"
#include <fstream>
#include <sstream>
#include <vector>
#include <map>
#include <iostream>
#include <iomanip>
void check(bool b,const char*e){if(!b)throw std::runtime_error(e);}
int main(int argc,char**argv){try{
 cart::J4StartFF k;
 check(k.step(0,.03,0,.02)==0,"Static holding must not trigger");
 check(k.step(.01,-.03,0,.02)==0,"Wrong error sign must not trigger");
 double old=0,max=0;for(int i=0;i<250;++i){double v=k.step(.01,.03,0,.02);check(std::abs(v)<=.5+1e-12&&std::abs(v-old)<=.02000000001,"Slew or amplitude");old=v;max=std::max(max,v);}
 check(max>.49&&k.output==0,"Timeout must ramp out and not retrigger in same movement");
 k.step(0,.03,0,.02);check(k.step(-.01,-.03,0,.02)<0,"Negative movement failed");
 k.cancel();check(k.output==0,"Fault cancel must zero");
 cart::J4StartFF v;v.step(.01,.03,0,.02);check(v.step(.01,.03,.04,.02)==0,"Moving response must withdraw");
 cart::J4StartFF e;e.step(.01,.03,0,.02);check(e.step(.01,0,0,.02)==0,"Goal reached must withdraw");
 cart::J4StartFF off;check(off.step(.01,.03,0,.02,false)==0,"Disabled FF emitted command");
 std::cout<<"PASS: static/wrong-sign inhibition, signed pulse, amplitude, slew, timeout/no-retrigger, motion/goal release, cancellation.\n";
 if(argc==3){std::ifstream in(argv[1]);std::ofstream out(argv[2]);std::string line,item;std::getline(in,line);std::istringstream hs(line);std::map<std::string,int> h;int j=0;while(std::getline(hs,item,','))h[item]=j++;out<<"t,ff_nm,nominal_velocity,error,filtered_velocity,active\n"<<std::setprecision(17);cart::J4StartFF replay;double pt=0,prev=0;bool first=true;
 while(std::getline(in,line)){std::istringstream ls(line);std::vector<std::string> x;while(std::getline(ls,item,','))x.push_back(item);auto get=[&](const std::string&s){return std::stod(x.at(h.at(s)));};double t=get("elapsed_s"),ref=get("q_ref4"),dt=first?.02:t-pt,vel=first?0:(ref-prev)/dt;double err=get("q_cmd4")-get("q_actual4"),actualvel=get("dq_filtered4");double ff=replay.step(vel,err,actualvel,dt);out<<t<<','<<ff<<','<<vel<<','<<err<<','<<actualvel<<','<<replay.active<<'\n';pt=t;prev=ref;first=false;}
 }
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
