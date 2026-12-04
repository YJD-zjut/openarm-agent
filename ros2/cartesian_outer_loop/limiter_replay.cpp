#include "core.hpp"
#include <fstream>
#include <sstream>
#include <iostream>
#include <map>
#include <iomanip>
#include <limits>
using namespace cart;
int main(int argc,char**argv){try{
 if(argc!=4)throw std::runtime_error("urdf raw_csv output_csv required");
 Model model(argv[1],"right");std::ifstream in(argv[2]);std::ofstream out(argv[3]);if(!in||!out)throw std::runtime_error("File open failed");out<<std::setprecision(17);
 std::string line;std::getline(in,line);std::map<std::string,int> header;std::istringstream hs(line);std::string name;int idx=0;while(std::getline(hs,name,','))header[name]=idx++;
 Config c;c.rate=.01;Loop legacy(c);c.uniform_scaling=true;Loop uniform(c);bool first=true;double previous=0;size_t samples=0;double parity=0;
 out<<"t_s,active,rate_scale,headroom_scale,selected_scale,legacy_Z_mm_s,uniform_Z_mm_s,raw_X,raw_Y,raw_Z,legacy_X,legacy_Y,legacy_Z,uniform_X,uniform_Y,uniform_Z";
 for(auto g:{"delta","legacy_increment","uniform_increment","legacy_correction","uniform_correction","legacy_cmd","uniform_cmd"})for(int j=1;j<=7;++j)out<<','<<g<<j;
 out<<'\n';
 while(std::getline(in,line)){
  std::vector<double> values;std::istringstream ls(line);std::string item;while(std::getline(ls,item,','))values.push_back(item=="closed"||item=="open"?0.:std::stod(item));auto get=[&](const std::string&s){return values.at(header.at(s));};
  auto qget=[&](const std::string&s){Q q;for(int j=0;j<7;++j)q[j]=get(s+std::to_string(j+1));return q;};
  double t=get("elapsed_s"),dt=first?.02:t-previous;Q ref=qget("q_ref"),q=qget("q_actual"),v=qget("dq_actual");
  if(first){
   // This historical first row is inside deadband; its post-step correction
   // equals pre-step correction. Invert only the velocity LPF first update.
   double alpha=1-std::pow(1-c.alpha,dt/.02);Q seed_filter=(qget("dq_filtered")-alpha*v)/(1-alpha);
   legacy.seed(qget("correction"),seed_filter);uniform.seed(qget("correction"),seed_filter);
   if((model.fk(ref).block<3,1>(0,3)-model.fk(q).block<3,1>(0,3)).norm()>c.deadband)throw std::runtime_error("First row seed requires deadband");
   first=false;
  }
  J j=model.jac(q);Eigen::Vector3d e=model.fk(ref).block<3,1>(0,3)-model.fk(q).block<3,1>(0,3);bool active=e.norm()>c.deadband;
  Q delta=Q::Zero();if(active)delta=j.transpose()*(j*j.transpose()+c.lambda*c.lambda*Eigen::Matrix3d::Identity()).ldlt().solve(e);
  double rate_scale=correction_scale(delta,Q::Zero(),c.rate*dt,std::numeric_limits<double>::max());
  double head_scale=correction_scale(delta,uniform.corr,std::numeric_limits<double>::max(),c.cap);
  double s=correction_scale(delta,uniform.corr,c.rate*dt,c.cap);Q old_l=legacy.corr,old_u=uniform.corr;
  auto l=legacy.step(model,ref,q,v,dt,true),u=uniform.step(model,ref,q,v,dt,true);Q dl=l.corr-old_l,du=u.corr-old_u;
  if(l.saturated||u.saturated)throw std::runtime_error("Joint clipping would change direction; replay needs review");
  if((du-s*delta).norm()>1e-12||du.cwiseAbs().maxCoeff()>c.rate*dt+1e-12||u.corr.cwiseAbs().maxCoeff()>c.cap+1e-12)throw std::runtime_error("Uniform constraint violation");
  parity=std::max(parity,(l.corr-qget("correction")).cwiseAbs().maxCoeff());
  Eigen::Vector3d raw=j*delta,cl=j*dl,cu=j*du;
  out<<t<<','<<active<<','<<rate_scale<<','<<head_scale<<','<<s<<','<<cl.z()/dt*1000<<','<<cu.z()/dt*1000;
  for(auto x:{raw,cl,cu})for(int k=0;k<3;++k)out<<','<<x[k];
  for(auto x:{delta,dl,du,l.corr,u.corr,l.cmd,u.cmd})for(int k=0;k<7;++k)out<<','<<x[k];
  out<<'\n';previous=t;++samples;
 }
 if(parity>1e-6)throw std::runtime_error("Legacy replay does not reproduce original corrections");
 std::cout<<"samples="<<samples<<" legacy_parity_max_rad="<<std::setprecision(17)<<parity<<" constraints=PASS hardware=NO\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
