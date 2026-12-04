#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
namespace cart {
struct J4StartFF {
 double amplitude=.5,slew=1.,duration=2.,speed_cutoff=.03,min_error=.001,motion_threshold=.0001;
 double output=0.,remaining=0.;int previous_direction=0;bool used=false,active=false;
 double step(double nominal_velocity,double error,double actual_velocity,double dt,bool enabled=true){
  if(!(std::isfinite(nominal_velocity)&&std::isfinite(error)&&std::isfinite(actual_velocity)&&dt>0&&dt<=.06))throw std::runtime_error("Invalid J4 start FF input");
  int dir=std::abs(nominal_velocity)>motion_threshold?(nominal_velocity>0?1:-1):0;
  if(dir!=previous_direction){used=false;active=false;previous_direction=dir;}
  if(enabled&&dir&&!used&&dir*error>min_error&&dir*actual_velocity<speed_cutoff){used=true;active=true;remaining=duration;}
  if(!enabled||!dir||dir*error<=min_error||dir*actual_velocity>=speed_cutoff||remaining<=0)active=false;
  double target=active?dir*amplitude:0.;output+=std::clamp(target-output,-slew*dt,slew*dt);
  if(active){remaining=std::max(0.,remaining-dt);if(remaining<1e-9)remaining=0.;}
  return output;
 }
 void cancel(){output=0.;remaining=0.;active=false;used=true;}
};
}
