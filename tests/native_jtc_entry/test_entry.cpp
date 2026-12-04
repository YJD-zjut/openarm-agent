// Uses the installed interpolation library, no node/executor/CAN or actuator.
#include <joint_trajectory_controller/trajectory.hpp>
#include <cmath>
#include <iostream>
#include <memory>
#include <stdexcept>

using joint_trajectory_controller::Trajectory;
using joint_trajectory_controller::TrajectoryPointConstIter;
using Point = trajectory_msgs::msg::JointTrajectoryPoint;

void require(bool value) {
  if (!value) throw std::runtime_error("Installed JTC entry regression failed");
}

double check(bool zero_first, double initial_velocity) {
  auto message = std::make_shared<trajectory_msgs::msg::JointTrajectory>();
  const double actual = .026894026092927348;
  const double reference = .02193484397650103;
  for (int i = 1; i <= 7; ++i) message->joint_names.push_back("joint"+std::to_string(i));
  Point initial;
  initial.positions.assign(7, actual);
  initial.velocities.assign(7, initial_velocity);
  Point first;
  first.positions.assign(7, reference);
  first.velocities.assign(7, 0.);
  first.time_from_start.nanosec = zero_first ? 0 : 200000000;
  Point last = first;
  last.time_from_start.sec = 4;
  last.time_from_start.nanosec = 0;
  message->points = {first, last};
  const rclcpp::Time start(int64_t{1000000000}, RCL_ROS_TIME);
  Trajectory trajectory(start, initial, message);
  double entry = 0.;
  for (const int64_t elapsed : {int64_t{0}, int64_t{1000000}, int64_t{10000000},
                               int64_t{100000000}, int64_t{200000000}, int64_t{4000000000}}) {
    Point output;
    TrajectoryPointConstIter a, b;
    const bool valid = trajectory.sample(
      start+rclcpp::Duration::from_nanoseconds(elapsed),
      joint_trajectory_controller::interpolation_methods::InterpolationMethod::VARIABLE_DEGREE_SPLINE,
      output, a, b);
    require(valid && output.positions.size() == 7);
    for (const auto q : output.positions) require(std::isfinite(q));
    if (elapsed == 0) entry = output.positions[0];
    if (zero_first) {
      require(std::abs(output.positions[0]-reference) < 1e-12);
      for (const auto velocity : output.velocities) require(std::isfinite(velocity) && std::abs(velocity) < 1e-12);
    }
    if (elapsed >= 200000000) require(std::abs(output.positions[0]-reference) < 1e-12);
  }
  if (!zero_first) require(std::abs(entry-actual) < 1e-12);
  std::cout << "first_point_sec=" << (zero_first ? 0. : .2)
            << " initial_reference=" << entry << '\n';
  return entry;
}

int main() {
  for (const double velocity : {0., -.03, .03}) {
    check(false, velocity);
    check(true, velocity);
  }
  std::cout << "Interpolation-only comparison passed; no controller update or physical safety claim\n";
}
