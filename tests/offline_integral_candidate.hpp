#pragma once

// Offline experiment only. Never included by the hardware driver.
#include "openarm_hardware/position_integral.hpp"
#include <stdexcept>

class OfflineIntegralCandidate {
 public:
  using Joints = openarm_hardware::PositionIntegral::Joints;
  explicit OfflineIntegralCandidate(double reverse_confirm_sec = .5)
      : confirm_(reverse_confirm_sec) {
    if (!std::isfinite(confirm_) || confirm_ <= 0)
      throw std::invalid_argument("invalid reversal confirmation interval");
  }

  Joints update(const Joints& target, const Joints& actual, double dt,
                bool enabled, bool fresh) {
    if (!enabled) {
      torque_.fill(0);
      reverse_time_.fill(0);
      initialized_ = false;
      return torque_;
    }
    if (!fresh || !std::isfinite(dt) || dt <= 0 || dt > .05) {
      reverse_time_.fill(0);
      return torque_;
    }
    for (size_t i = 0; i < 7; ++i) {
      if (!std::isfinite(target[i]) || !std::isfinite(actual[i])) {
        reverse_time_.fill(0);
        return torque_;
      }
    }
    if (!initialized_) {
      previous_ = target;
      initialized_ = true;
      return torque_;
    }
    for (size_t i = 0; i < 7; ++i) {
      const double error = target[i] - actual[i];
      const bool eligible = std::abs(target[i] - previous_[i]) / dt <= .03 &&
                            std::abs(error) > .0015 && std::abs(error) <= .08;
      const bool reverse = eligible && error * torque_[i] < 0;
      reverse_time_[i] = reverse ? reverse_time_[i] + dt : 0;
      if (!eligible) continue;
      double increment = std::clamp(limits_.gains[i] * error * dt,
                                   -limits_.slew[i] * dt, limits_.slew[i] * dt);
      if (reverse && reverse_time_[i] >= confirm_) {
        // Use the existing slew bound to unload toward zero, never across it.
        increment = -std::copysign(
            std::min(std::abs(torque_[i]), limits_.slew[i] * dt), torque_[i]);
      }
      torque_[i] = std::clamp(torque_[i] + increment,
                              -limits_.limits[i], limits_.limits[i]);
    }
    previous_ = target;
    return torque_;
  }

 private:
  openarm_hardware::PositionIntegral limits_;
  Joints torque_{}, previous_{}, reverse_time_{};
  bool initialized_ = false;
  double confirm_;
};
