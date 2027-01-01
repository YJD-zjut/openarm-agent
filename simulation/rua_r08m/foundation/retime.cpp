// Local binding to the installed MIT Ruckig library (ROS Humble 0.9.2).
// One path coordinate. Every axis follows the existing, already swept segment.
#include <ruckig/ruckig.hpp>
#include <array>
#include <cmath>
#include <exception>

static int sample_ms(int base, const double* pva, double* out, int count) noexcept {
  try {
    if (base < 1) return -1;
    constexpr double dt = 0.001;
    const double T = base * dt;
    ruckig::Ruckig<1> otg(dt);
    ruckig::InputParameter<1> in;
    ruckig::Trajectory<1> trajectory;
    in.current_position = {0.0};
    in.target_position = {1.0};
    in.current_velocity = in.target_velocity = {0.0};
    in.current_acceleration = in.target_acceleration = {0.0};
    if (pva) {
      // Preserve the committed reference up to this knot. Ruckig's
      // velocity interface leaves stopping position unconstrained.
      for (int i=0; i<3; ++i) if (!std::isfinite(pva[i])) return -6;
      in.control_interface = ruckig::ControlInterface::Velocity;
      in.current_position = {pva[0]};
      in.current_velocity = {pva[1]};
      in.current_acceleration = {pva[2]};
    }
    // Derivatives of the old 3t^2-2t^3 reference. Bounding jerk at
    // its interior magnitude removes its endpoint acceleration jumps.
    in.max_velocity = {1.5 / T};
    in.max_acceleration = {6.0 / (T*T)};
    in.max_jerk = {12.0 / (T*T*T)};
    in.duration_discretization = ruckig::DurationDiscretization::Discrete;
    if (otg.calculate(in, trajectory) < 0) return -2;
    const double duration = trajectory.get_duration();
    if (!std::isfinite(duration) || duration <= 0 || (!pva && duration < T)) return -3;
    const int n = int(std::lround(duration/dt));
    if (!out) return n;
    if (count != n || std::abs(n*dt-duration)>1e-9) return -4;
    for (int i=0; i<=n; ++i) {
      std::array<double,1> p,v,a;
      trajectory.at_time(i*dt,p,v,a);
      out[3*i]=p[0]; out[3*i+1]=v[0]; out[3*i+2]=a[0];
    }
    return n;
  } catch (...) {
    return -5;
  }
}

extern "C" int profile_ms(int base, double* out, int count) noexcept {
  return sample_ms(base, nullptr, out, count);
}

extern "C" int brake_ms(int base, const double* pva, double* out, int count) noexcept {
  if (!pva) return -6;
  return sample_ms(base, pva, out, count);
}
