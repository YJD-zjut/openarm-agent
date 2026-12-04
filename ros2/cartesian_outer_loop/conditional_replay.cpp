#include "core.hpp"
#include <fstream>
#include <sstream>
#include <iostream>
#include <map>
#include <iomanip>
using namespace cart;
int main(int argc,char**argv){try{
 if(argc!=4)throw std::runtime_error("urdf input_csv output_csv required; offline only");
 Model m(argv[1],"right");std::ifstream in(argv[2]);std::ofstream out(argv[3]);if(!in||!out)throw std::runtime_error("file error");
 std::string line,item;std::getline(in,line);std::map<std::string,size_t> header;std::istringstream hs(line);size_t k=0;while(std::getline(hs,item,','))header[item]=k++;
 Config c;c.rate=.01;c.uniform_scaling=true;Loop original(c);c.deadband=.002;Loop candidate(c);bool first=true;double prev=0,parity=0,command_parity=0,max_rate=0,max_cap=0;size_t count=0;
 out<<std::setprecision(17)<<"t_s,error_norm_mm,old_active,candidate_active";for(auto prefix:{"old_corr","candidate_corr","candidate_cmd"})for(int j=1;j<=7;++j)out<<','<<prefix<<j;out<<'\n';
 while(std::getline(in,line)){
  std::vector<std::string> values;std::istringstream ls(line);while(std::getline(ls,item,','))values.push_back(item);
  auto get=[&](const std::string& n){return std::stod(values.at(header.at(n)));};auto qget=[&](const std::string& n){Q x;for(int j=0;j<7;++j)x[j]=get(n+std::to_string(j+1));return x;};
  double t=get("elapsed_s"),dt=first?.02:t-prev;Q ref=qget("q_ref"),q=qget("q_actual"),dq=qget("dq_actual");bool update=!first;
  if(first){if(t!=0.)throw std::runtime_error("Replay requires seed-preview first row");original.seed(qget("correction"),qget("dq_filtered"));candidate.seed(original.corr,original.filtered);first=false;}
  auto previous=candidate.corr;auto a=original.step(m,ref,q,dq,dt,true,update),b=candidate.step(m,ref,q,dq,dt,true,update);
  parity=std::max(parity,(a.corr-qget("correction")).cwiseAbs().maxCoeff());command_parity=std::max(command_parity,(a.cmd-qget("q_cmd")).cwiseAbs().maxCoeff());
  max_rate=std::max(max_rate,((b.corr-previous)/dt).cwiseAbs().maxCoeff());max_cap=std::max(max_cap,b.corr.cwiseAbs().maxCoeff());if(max_rate>.0100000001||max_cap>.0800000001)throw std::runtime_error("Candidate rate/cap failed");
  out<<t<<','<<a.error.norm()*1000<<','<<(update&&a.error.norm()>.001)<<','<<(update&&b.error.norm()>.002);for(auto x:{a.corr,b.corr,b.cmd})for(int j=0;j<7;++j)out<<','<<x[j];out<<'\n';prev=t;++count;
 }
 if(parity>1e-10||command_parity>1e-10)throw std::runtime_error("Original calculation not reproduced");
 std::cout<<std::setprecision(17)<<"{\"samples\":"<<count<<",\"original_correction_parity_rad\":"<<parity<<",\"original_command_parity_rad\":"<<command_parity<<",\"candidate_max_rate_rad_s\":"<<max_rate<<",\"candidate_max_correction_rad\":"<<max_cap<<",\"hardware_opened\":false,\"feedback_is_fixed_history\":true}\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
