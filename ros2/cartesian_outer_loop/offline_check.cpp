#include <array>
#include "core.hpp"
#include <fstream>
#include <iostream>
#include <sstream>
void require(bool b,const char* s){if(!b)throw std::runtime_error(s);}
int main(int argc,char**argv){try{
 require(argc==4,"urdf output reference_csv required");cart::Model m(argv[1],"right");cart::Q q;q<<.256923781,.293545434,-.221828031,1.1270695,.224116884,.312237736,.258831159;
 // Independent constraints: proportionality, step bounds, cumulative bounds,
 // and outward/inward motion at both cap signs.
 for(int k=0;k<10000;++k){
  cart::Q delta,corr;for(int j=0;j<7;++j){delta[j]=.1*std::sin(k*1.73+j*.91);corr[j]=.08*std::cos(k*.37+j*1.13);}
  double s=cart::correction_scale(delta,corr,.0002,.08);auto increment=(s*delta).eval();auto next=(corr+increment).eval();
  require(s>=0&&s<=1,"Uniform scalar outside [0,1]");require(increment.cwiseAbs().maxCoeff()<=.0002+1e-14,"Uniform rate bound");require(next.cwiseAbs().maxCoeff()<=.08+1e-14,"Uniform headroom bound");
 }
 cart::Q bound=cart::Q::Zero(),direction=cart::Q::Ones();bound[0]=.08;
 require(cart::correction_scale(direction,bound,.0002,.08)==0,"Outward cap must stop whole vector");
 direction[0]=-1;require(cart::correction_scale(direction,bound,.0002,.08)>0,"Inward cap must allow recovery");
 bound[0]=-.08;require(cart::correction_scale(direction,bound,.0002,.08)==0,"Negative outward cap");
 require(cart::correction_scale(cart::Q::Zero(),bound,.0002,.08)==1,"Zero delta scaling");
 auto p=m.fk(q).block<3,1>(0,3).eval();auto j=m.jac(q);double worst=0;
 for(int i=0;i<7;++i){cart::Q a=q,b=q;a[i]+=1e-6;b[i]-=1e-6;Eigen::Vector3d v=(m.fk(a).block<3,1>(0,3)-m.fk(b).block<3,1>(0,3))/2e-6;worst=std::max(worst,(v-j.col(i)).norm());}require(worst<1e-8,"Jacobian mismatch");
 Eigen::Vector3d goal=p+Eigen::Vector3d(0,.02,0);cart::Q ref=m.ik(goal,q);require((m.fk(ref).block<3,1>(0,3)-goal).norm()<1e-5,"IK inaccurate");
 cart::Loop open,closed;auto a=open.step(m,ref,q,cart::Q::Zero(),.02,false);require((a.cmd-ref).norm()==0,"Open must be exact reference");
 auto b=closed.step(m,ref,q,cart::Q::Zero(),.02,true);require(b.corr.cwiseAbs().maxCoeff()<=.000400000001,"Rate limit");
 cart::Loop half;auto h=half.step(m,ref,q,cart::Q::Zero(),.01,true);require(h.corr.cwiseAbs().maxCoeff()<=.000200000001,"dt scaling");
 cart::Loop saturated;for(int k=0;k<1000;++k)saturated.step(m,ref,q,cart::Q::Zero(),.02,true);require(saturated.corr.cwiseAbs().maxCoeff()<=.08000000001,"Repeated accumulation exceeded cap");
 auto saved=closed.corr;closed.step(m,q,q,cart::Q::Zero(),.02,true);require((closed.corr-saved).norm()==0,"Deadband must freeze correction");
 cart::Loop damp;cart::Q vel=cart::Q::Constant(.1);auto d=damp.step(m,q,q,vel,.02,true);require(std::abs(d.cmd[0]-q[0]+.0018)<1e-12,"Velocity damping sign/filter");
 // Synthetic biased position plant. This validates feedback logic, not hardware performance.
 cart::Loop ctl;cart::Q actual=q,bias=cart::Q::Zero(); bias[1]=.015; bias[2]=-.012; actual=ref-bias;double initial=(m.fk(ref).block<3,1>(0,3)-m.fk(actual).block<3,1>(0,3)).norm();double maximum=0;
 for(int k=0;k<1500;++k){auto r=ctl.step(m,ref,actual,cart::Q::Zero(),.02,true);maximum=std::max(maximum,r.corr.cwiseAbs().maxCoeff());actual+=.1*(r.cmd-bias-actual);}
 double final=(m.fk(ref).block<3,1>(0,3)-m.fk(actual).block<3,1>(0,3)).norm();std::cout<<"synthetic "<<initial<<" -> "<<final<<" cap "<<maximum<<"\n";require(final<initial*.5 && final<=.001,"Static hold did not reduce synthetic error");require(maximum<=.08000000001,"Correction cap");
 for(int code=0;code<=65535;++code){double decoded=code*25./65535.-12.5;double stable=cart::stable_position(decoded);int encoded=int((stable+12.5)*65535./25.);require(encoded==code,"Existing position code was not preserved");}
 cart::Loop resumed;resumed.seed(ctl.corr,ctl.filtered);auto continued=ctl.step(m,ref,actual,cart::Q::Zero(),.02,true);auto restored=resumed.step(m,ref,actual,cart::Q::Zero(),.02,true);require((continued.cmd-restored.cmd).norm()<1e-12,"Resumed controller command differs from continuous controller");
 bool bad_seed=false;try{resumed.seed(cart::Q::Constant(.081),cart::Q::Zero());}catch(const std::exception&){bad_seed=true;}require(bad_seed,"Resume seed exceeded correction cap");
 cart::Q handoff_c=cart::Q::Zero(),handoff_v=cart::Q::Constant(.003);handoff_c[3]=-.0112;
 cart::Loop handoff;handoff.seed(handoff_c,handoff_v);auto first=handoff.step(m,q,q,vel,.02,true,false);
 require((handoff.corr-handoff_c).norm()==0&&(handoff.filtered-handoff_v).norm()==0,"Seed preview mutated state");
 require((first.cmd-(q+handoff_c-handoff.c.damping*handoff_v)).norm()<1e-12,"First command did not preserve seeded output");
 cart::Loop original_default,explicit_update;original_default.seed(handoff_c,handoff_v);explicit_update.seed(handoff_c,handoff_v);
 auto od=original_default.step(m,ref,q,vel,.02,true);auto eu=explicit_update.step(m,ref,q,vel,.02,true,true);
 require((od.cmd-eu.cmd).norm()==0,"Default controller update changed");
 std::ifstream trajectory(argv[3]);require(bool(trajectory),"Cannot read A reference");std::string line;std::getline(trajectory,line);size_t samples=0;cart::Loop exact;
 while(std::getline(trajectory,line)){std::replace(line.begin(),line.end(),',',' ');std::istringstream stream(line);double time;cart::Q reference;stream>>time;for(int i=0;i<7;++i)stream>>reference[i];require(bool(stream),"Malformed A reference");auto r=exact.step(m,reference,reference,cart::Q::Zero(),.02,true);require((r.cmd-reference).norm()<1e-12&&r.corr.norm()==0,"Trajectory produced anticipatory correction");++samples;}
 require(samples==4600,"Incomplete A replay");
 cart::Model left(argv[1],"left");auto lj=left.jac(q);for(int i=0;i<7;++i){auto qa=q;qa[i]+=1e-6;Eigen::Vector3d numeric=(left.fk(qa).block<3,1>(0,3)-left.fk(q).block<3,1>(0,3))/1e-6;require((numeric-lj.col(i)).norm()<1e-6,"Left Jacobian mismatch");}
 double pose_jacobian_error=0, pose_ratio=0;
 for(const cart::Model* model : {&m,&left}){
  for(const cart::Q& pose : std::array<cart::Q,2>{q,model->clip(cart::Q::Zero())}){
   const auto jac=model->jac6(pose);
   for(int j=0;j<7;++j){
    cart::Q plus=pose,minus=pose;plus[j]+=1e-6;minus[j]-=1e-6;
    const auto a=model->fk(plus),b=model->fk(minus);
    cart::Twist numeric;
    numeric<<(a.block<3,1>(0,3)-b.block<3,1>(0,3))/2e-6,
      cart::rotation_error(a.block<3,3>(0,0),b.block<3,3>(0,0))/2e-6;
    pose_jacobian_error=std::max(pose_jacobian_error,(numeric-jac.col(j)).norm());
   }
   cart::Config config;config.pose6d=true;config.uniform_scaling=true;
   config.deadband=0;config.rotation_deadband=0;config.rate=.01;
   cart::Loop pose_loop(config);
   cart::Q target=model->clip(pose+cart::Q::Constant(.01));
   auto first=pose_loop.step(*model,target,pose,cart::Q::Zero(),.02,true,false);
   require((first.cmd-target).norm()<1e-12,"6D first command changed");
   auto next=pose_loop.step(*model,target,pose,cart::Q::Zero(),.02,true);
   require(next.corr.allFinite()&&next.corr.cwiseAbs().maxCoeff()<=.0002+1e-13,"6D near-singular rate bound");
   auto frozen=pose_loop.step(*model,target,pose,cart::Q::Zero(),.02,true,true,false);
   require((frozen.corr-next.corr).norm()==0,"6D freeze changed correction");
   auto corrected=model->fk(model->clip(pose+next.corr)),initial=model->fk(pose),goal=model->fk(target);
   auto score=[&](const Eigen::Matrix4d& actual){
    return (goal.block<3,1>(0,3)-actual.block<3,1>(0,3)).squaredNorm()+
      .08*.08*cart::rotation_error(goal.block<3,3>(0,0),actual.block<3,3>(0,0)).squaredNorm();
   };
   require(score(corrected)<score(initial),"6D correction sign");
   pose_ratio=std::max(pose_ratio,std::sqrt(score(corrected)/score(initial)));
  }
 }
 require(pose_jacobian_error<1e-8,"6D base-frame Jacobian mismatch");
 std::cout<<"6D finite-difference error "<<pose_jacobian_error<<", worst one-step weighted error ratio "<<pose_ratio<<"\n";
 std::ofstream out(argv[2]);require(bool(out),"Cannot create report");out<<"{\"passed\":true,\"jacobian_max_error\":"<<worst<<",\"synthetic_initial_error_m\":"<<initial<<",\"synthetic_final_error_m\":"<<final<<",\"max_correction_rad\":"<<maximum<<",\"A_replayed_samples\":4600,\"hardware_tested\":false}\n";
 std::cout<<"PASS: Jacobian, IK, exact open mode, rate/dt, deadband, damping, static hold and cap. Synthetic error "<<initial<<" -> "<<final<<" m\n";
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
