#pragma once
#include <Eigen/Dense>
#include <kdl_parser/kdl_parser.hpp>
#include <kdl/chainfksolverpos_recursive.hpp>
#include <kdl/chainjnttojacsolver.hpp>
#include <urdf/model.h>
#include <algorithm>
#include <stdexcept>
namespace cart {
using Q=Eigen::Matrix<double,7,1>;
using J=Eigen::Matrix<double,3,7>;
using J6=Eigen::Matrix<double,6,7>;
using Twist=Eigen::Matrix<double,6,1>;
inline Eigen::Vector3d rotation_error(const Eigen::Matrix3d& target,const Eigen::Matrix3d& actual){
 Eigen::AngleAxisd error(target*actual.transpose());
 return error.angle()*error.axis();
}
// Same bin-centre convention as scripts/position_code_math.py; hardware codec unchanged.
inline int position_code(double q){
 if(!std::isfinite(q)||q < -12.5||q>12.5)throw std::runtime_error("Position outside existing MIT range");
 const double scaled=(q+12.5)/25.*65535.;
 const double nearest=std::round(scaled);
 return std::abs(scaled-nearest)<1e-9?int(nearest):int(scaled);
}
inline double stable_position(double q){
 return std::min((position_code(q)+.5)*25./65535.-12.5,12.5);
}
struct Config { double deadband=.001, rate=.02, cap=.08, damping=.06, lambda=.02, alpha=.3; bool uniform_scaling=false, pose6d=false; double rotation_length=.08, rotation_deadband=.03490658503988659; };
// One scalar respects BOTH per-step speed and remaining cumulative headroom.
// A joint at its bound blocks outward motion of the whole vector, but can move inward.
inline double correction_scale(const Q& delta,const Q& corr,double step_limit,double cap){
 double scale=1.;
 for(int i=0;i<7;++i){
  if(delta[i]==0.)continue;
  scale=std::min(scale,step_limit/std::abs(delta[i]));
  const double room=delta[i]>0 ? cap-corr[i] : cap+corr[i];
  scale=std::min(scale,std::max(0.,room)/std::abs(delta[i]));
 }
 return scale;
}
struct Model {
 KDL::Chain chain; Q low,high; std::vector<std::string> names;
 explicit Model(const std::string& path,const std::string& side) {
  KDL::Tree tree; urdf::Model robot;
  if(!robot.initFile(path)||!kdl_parser::treeFromUrdfModel(robot,tree)||!tree.getChain("openarm_body_link0","openarm_"+side+"_hand_tcp",chain)||chain.getNrOfJoints()!=7) throw std::runtime_error("Invalid seven-joint TCP chain");
  int i=0; for(auto& s:chain.segments) if(s.getJoint().getType()!=KDL::Joint::None) {
   auto name=s.getJoint().getName(); auto joint=robot.getJoint(name);
   if(!joint||!joint->limits) throw std::runtime_error("Missing joint limits");
   names.push_back(name); low[i]=joint->limits->lower; high[i]=joint->limits->upper; ++i;
  }
 }
 KDL::JntArray array(const Q& q) const {KDL::JntArray a(7);for(int i=0;i<7;++i)a(i)=q[i];return a;}
 Eigen::Matrix4d fk(const Q& q) const {
  KDL::ChainFkSolverPos_recursive solver(chain); KDL::Frame f;
  if(solver.JntToCart(array(q),f)<0)throw std::runtime_error("FK failed");
  Eigen::Matrix4d t=Eigen::Matrix4d::Identity();for(int r=0;r<3;++r){t(r,3)=f.p[r];for(int c=0;c<3;++c)t(r,c)=f.M(r,c);}return t;
 }
 J6 jac6(const Q& q) const {KDL::ChainJntToJacSolver solver(chain);KDL::Jacobian j(7);if(solver.JntToJac(array(q),j)<0)throw std::runtime_error("Jacobian failed");return j.data;}
 J jac(const Q& q)const {return jac6(q).topRows<3>();}
 Q clip(const Q& q)const{return q.cwiseMax(low).cwiseMin(high);}
 Q ik(const Eigen::Vector3d& p,Q q)const {
  for(int k=0;k<400;++k){Eigen::Vector3d e=p-fk(q).block<3,1>(0,3);if(e.norm()<1e-5)return q;J j=jac(q);Q d=j.transpose()*(j*j.transpose()+.0025*Eigen::Matrix3d::Identity()).ldlt().solve(e);q=clip(q+d.cwiseMax(-.05).cwiseMin(.05));}
  throw std::runtime_error("Position IK did not converge");
 }
};
struct Result {Q cmd,corr,filtered,damping;Eigen::Vector3d target,actual,error,rotation_error_base;double orientation;bool saturated;};
struct Loop {
 Config c;Q corr=Q::Zero(),filtered=Q::Zero();
 explicit Loop(Config config={}):c(config){if(!(c.deadband>=0&&c.rate>0&&c.cap>0&&c.damping>=0&&c.lambda>0&&c.alpha>0&&c.alpha<=1))throw std::runtime_error("Invalid outer-loop configuration");
  if(c.pose6d&&(!c.uniform_scaling||!std::isfinite(c.rotation_length)||c.rotation_length<=0||
      !std::isfinite(c.rotation_deadband)||c.rotation_deadband<0))
   throw std::runtime_error("Invalid 6D weighting, deadband or limiter");
 }
 void seed(const Q& correction,const Q& velocity_filter){
  if(!correction.allFinite()||!velocity_filter.allFinite()||correction.cwiseAbs().maxCoeff()>c.cap)throw std::runtime_error("Invalid resumed correction/filter state");
  corr=correction;filtered=velocity_filter;
 }
 Result step(const Model& m,const Q& ref,const Q& q,const Q& dq,double dt,bool closed,bool update=true,bool integrate=true){
  if(!q.allFinite()||!dq.allFinite()||!ref.allFinite()||!(dt>0&&dt<=.06))throw std::runtime_error("Invalid state/control interval");
  Result r;auto tf=m.fk(ref),ta=m.fk(q);r.target=tf.block<3,1>(0,3);r.actual=ta.block<3,1>(0,3);r.error=r.target-r.actual;
  r.rotation_error_base=cart::rotation_error(tf.block<3,3>(0,0),ta.block<3,3>(0,0));
  r.orientation=r.rotation_error_base.norm();
  double alpha=1-std::pow(1-c.alpha,dt/.02);if(update)filtered=(1-alpha)*filtered+alpha*dq;
  r.damping=closed ? Q(c.damping*filtered) : Q(Q::Zero());
  if(closed&&update&&integrate&&c.pose6d&&
      (r.error.norm()>c.deadband||r.orientation>c.rotation_deadband)){
   J6 weighted=m.jac6(q);
   weighted.bottomRows<3>()*=c.rotation_length;
   Twist error;
   error<<r.error,c.rotation_length*r.rotation_error_base;
   Q delta=weighted.transpose()*(weighted*weighted.transpose()+
       c.lambda*c.lambda*Eigen::Matrix<double,6,6>::Identity()).ldlt().solve(error);
   if(!delta.allFinite())throw std::runtime_error("Non-finite pose correction");
   double scale=correction_scale(delta,corr,c.rate*dt,c.cap);
   const Q base=ref+corr-r.damping;
   for(int j=0;j<7;++j){
    if(delta[j]>0)scale=std::min(scale,std::max(0.,m.high[j]-base[j])/delta[j]);
    if(delta[j]<0)scale=std::min(scale,std::max(0.,base[j]-m.low[j])/-delta[j]);
   }
   corr+=scale*delta;
  }
  if(closed&&update&&integrate&&!c.pose6d&&r.error.norm()>c.deadband){
   J j=m.jac(q);Q delta=j.transpose()*(j*j.transpose()+c.lambda*c.lambda*Eigen::Matrix3d::Identity()).ldlt().solve(r.error);
   if(c.uniform_scaling)corr+=correction_scale(delta,corr,c.rate*dt,c.cap)*delta;
   else corr=(corr+delta.cwiseMax(-c.rate*dt).cwiseMin(c.rate*dt)).cwiseMax(-c.cap).cwiseMin(c.cap);
  }
  Q raw=closed ? Q(ref+corr-r.damping) : ref;r.cmd=m.clip(raw);r.saturated=(raw-r.cmd).norm()>1e-12;
  // Prevent accumulating invisible correction behind a joint limit.
  if(closed&&c.pose6d&&r.saturated)throw std::runtime_error("6D command exceeds joint limits");
  if(closed&&update&&integrate&&r.saturated)corr=(r.cmd-ref+r.damping).cwiseMax(-c.cap).cwiseMin(c.cap);
  r.corr=corr;r.filtered=filtered;return r;
 }
};
}
