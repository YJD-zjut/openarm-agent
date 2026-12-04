#pragma once
// Offline helper only; never included by or deployed to the hardware plugin.
#include "openarm_hardware/position_integral.hpp"

class OfflineJ1Freeze {
 public:
  using Joints = openarm_hardware::PositionIntegral::Joints;
  void freeze(bool value) { frozen_ = value; }
  Joints update(const Joints& target, const Joints& actual, double dt,
                bool enabled, bool fresh) {
    if (!enabled) {
      torque_.fill(0);
      initialized_ = false;
      return torque_;
    }
    if (!fresh || !std::isfinite(dt) || dt <= 0 || dt > .05) return torque_;
    for (size_t i = 0; i < 7; ++i)
      if (!std::isfinite(target[i]) || !std::isfinite(actual[i])) return torque_;
    if (!initialized_) {
      previous_ = target;
      initialized_ = true;
      return torque_;
    }
    for (size_t i = 0; i < 7; ++i) {
      if (i == 0 && frozen_) continue;
      const double error = target[i]-actual[i];
      if (std::abs(target[i]-previous_[i])/dt <= .03 &&
          std::abs(error) > .0015 && std::abs(error) <= .08) {
        const double increment = std::clamp(bounds_.gains[i]*error*dt,
            -bounds_.slew[i]*dt,bounds_.slew[i]*dt);
        torque_[i] = std::clamp(torque_[i]+increment,
            -bounds_.limits[i],bounds_.limits[i]);
      }
    }
    // Keep target history current while frozen; no hidden accumulated update.
    previous_ = target;
    return torque_;
  }
 private:
  openarm_hardware::PositionIntegral bounds_;
  Joints torque_{},previous_{};
  bool frozen_ = false,initialized_ = false;
};
