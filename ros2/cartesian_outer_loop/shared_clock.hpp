#pragma once
#include "core.hpp"
namespace cart {
struct ClockMotion {double begin,end;Q from,to;bool governed;};
// Optional nominal reference clock only. Loop/filter always receive real dt.
struct SharedClock {
 std::vector<ClockMotion> motions;
 Q initial,origin,wire_origin,levers;double tau=0.,rate=1.,impact=0.,requested=1.;int phase=-1;
 Q sample(double t)const{
  Q previous=initial;
  for(const auto& m:motions){
   if(t<m.begin)return previous;
   if(t<m.end){double s=(t-m.begin)/(m.end-m.begin);return m.from+(s*s*s*(10+s*(-15+6*s)))*(m.to-m.from);}
   previous=m.to;
  }return previous;
 }
 Q velocity(double t)const{
  for(const auto& m:motions)if(t>=m.begin&&t<m.end){double s=(t-m.begin)/(m.end-m.begin);return (30*s*s*(1-s)*(1-s)/(m.end-m.begin))*(m.to-m.from)*rate;}
  return Q::Zero();
 }
 void advance(const Q& actual,const Q& wire,const J& jac,double dt,double end){
  if(!actual.allFinite()||!wire.allFinite()||!std::isfinite(dt)||dt<=0||dt>.06)throw std::runtime_error("Invalid shared clock input/cycle");
  int active=-1;for(size_t i=0;i<motions.size();++i)if(motions[i].governed&&tau>=motions[i].begin&&tau<motions[i].end)active=int(i);
  impact=0.;requested=1.;
  if(active>=0){
   if(phase!=active){origin=actual;wire_origin=wire;for(int j=0;j<7;++j)levers[j]=jac.col(j).norm();}
   const auto& m=motions[active];const Q nominal=sample(tau);
   for(int j=0;j<7;++j){
    double delta=m.to[j]-m.from[j];if(std::abs(delta)<.1*std::acos(-1.)/180.)continue;
    double sign=delta>0?1.:-1.,actual_inc=actual[j]-origin[j];
    double nominal_lag=sign*(nominal[j]-m.from[j]-actual_inc),wire_lag=sign*(wire[j]-wire_origin[j]-actual_inc);
    double lag=std::min(std::max(0.,nominal_lag),std::max(0.,wire_lag));
    impact=std::max(impact,levers[j]*std::max(0.,lag-2.*25./65535.)*1000.);
   }
   double x=std::clamp(impact-1.,0.,1.);requested=1.-.65*x*x*(3.-2.*x);
  }
  phase=active;double old=rate;rate+=(1.-std::exp(-dt/.6))*(requested-rate);tau=std::min(end,tau+.5*(old+rate)*dt);
 }
};
}
