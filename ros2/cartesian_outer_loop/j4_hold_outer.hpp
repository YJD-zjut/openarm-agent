#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace cart {
// A single smooth transition of an inherited correction, not another integrator.
struct J4CorrectionWithdrawal {
 double rate,start=0.,initial=0.,duration=0.,retained=0.;bool active=false;
 explicit J4CorrectionWithdrawal(double r):rate(r){if(!std::isfinite(r)||r<=0)throw std::runtime_error("Invalid withdrawal rate");}
 void begin(double when,double correction,double nominal_direction){
  if(!std::isfinite(when)||!std::isfinite(correction)||!std::isfinite(nominal_direction))throw std::runtime_error("Invalid withdrawal seed");
  start=when;initial=retained=correction;duration=1.875*std::abs(initial)/rate;
  active=correction*nominal_direction<0.;
 }
 double value(double when){
  if(!std::isfinite(when)||when<start)throw std::runtime_error("Invalid withdrawal time");
  if(!active)return retained;
  const double s=std::clamp((when-start)/duration,0.,1.);
  const double blend=s*s*s*(10.+s*(-15.+6.*s));
  const double result=initial*(1.-blend);
  retained=result;
  if(s>=1.)active=false;
  return result;
 }
 void cancel(){active=false;}
};
// Position-command correction only. No torque/velocity command or CAN ownership.
struct J4HoldOuter {
 double rate,cap,deadband,correction=0.;
 bool active=false,limited=false;
 J4HoldOuter(double r,double c,double db,double seed=0.):rate(r),cap(c),deadband(db),correction(seed){
  if(!std::isfinite(r)||!std::isfinite(c)||!std::isfinite(db)||!std::isfinite(seed)||r<=0||c<=0||db<0||std::abs(seed)>c)
   throw std::runtime_error("Invalid J4 hold outer-loop configuration");
 }
 double step(double nominal,double actual,double tcp_lever,double dt,bool hold,double low,double high){
  if(!std::isfinite(nominal)||!std::isfinite(actual)||!std::isfinite(tcp_lever)||!std::isfinite(dt)||dt<=0||dt>.06||tcp_lever<0||!std::isfinite(low)||!std::isfinite(high)||low>high)
   throw std::runtime_error("Invalid J4 hold outer-loop input");
  const double error=nominal-actual;
  // Reuse the existing 1mm positional deadband through J4's local TCP lever.
  active=hold && std::abs(error)*tcp_lever>deadband;
  const double previous=correction;
  if(active){
   const double delta=std::clamp(error,-rate*dt,rate*dt);
   correction=std::clamp(correction+delta,-cap,cap);
  }
  const double raw=nominal+correction;
  const double command=std::clamp(raw,low,high);
  // Anti-windup: keep only correction actually represented in the command.
  if(raw!=command)correction=command-nominal;
  limited=(raw!=command)||(active&&std::abs(correction-previous)+1e-12<std::min(std::abs(error),rate*dt));
  return command;
 }
};
}
