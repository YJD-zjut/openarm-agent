#pragma once

// Offline fixture only. Not installed, included or loaded by the robot driver.
#include <algorithm>
#include <cmath>
#include <stdexcept>

class OfflineJ4ReversalCandidate {
 public:
  explicit OfflineJ4ReversalCandidate(double retained_nm) : torque_(retained_nm) {
    if (!std::isfinite(retained_nm) || std::abs(retained_nm) > 1.5)
      throw std::invalid_argument("Invalid retained J4 integral");
  }

  double step(double target, double actual, double dt, bool feedback_fresh,
              bool candidate_enabled = false) {
    if (candidate_enabled != was_enabled_) reverse_time_ = 0;
    was_enabled_ = candidate_enabled;
    if (!feedback_fresh || !std::isfinite(target) || !std::isfinite(actual) ||
        !std::isfinite(dt) || dt <= 0 || dt > .05) {
      reverse_time_ = 0;
      return torque_;
    }
    if (!initialized_) {
      previous_target_ = target;
      initialized_ = true;
      return torque_;
    }
    const double speed = std::abs(target-previous_target_)/dt;
    previous_target_ = target;
    const double error = target-actual;
    const bool bounded = speed <= .03 && std::abs(error) <= .08;
    const bool reverse = candidate_enabled && bounded && error*torque_ < 0 &&
                         std::abs(error) > 2*25./65535.;
    reverse_time_ = reverse ? reverse_time_+dt : 0;
    double increment = 0;
    // Existing J4 PI arithmetic, unchanged when the candidate is disabled.
    if (bounded && std::abs(error) > .0015)
      increment = std::clamp(12.*error*dt, -.4*dt, .4*dt);
    if (reverse && reverse_time_ >= .5) {
      // Continuous output at the existing slew bound; not safe load removal
      // merely because this is numerically bounded. Never crosses zero here.
      increment = -std::copysign(std::min(std::abs(torque_), .4*dt), torque_);
    }
    torque_ = std::clamp(torque_+increment, -1.5, 1.5);
    return torque_;
  }

 private:
  double torque_, previous_target_{}, reverse_time_{};
  bool initialized_{false}, was_enabled_{false};
};
