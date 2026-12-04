// Independent plan-only host using installed MoveIt public APIs. No vendor patch.
#include <moveit/moveit_cpp/moveit_cpp.h>
#include <moveit/move_group/move_group_capability.h>
#include <moveit/move_group/move_group_context.h>
#include <pluginlib/class_loader.hpp>
#include <rclcpp/rclcpp.hpp>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <thread>
#include <vector>

namespace { volatile std::sig_atomic_t stop_requested = 0;
void stop(int) { stop_requested = 1; }
}
int main(int argc, char** argv) {
  if (!std::getenv("ROS_DOMAIN_ID") || std::string(std::getenv("ROS_DOMAIN_ID")) != "73" ||
      !std::getenv("ROS_LOCALHOST_ONLY") || std::string(std::getenv("ROS_LOCALHOST_ONLY")) != "1") return 2;
  rclcpp::init(argc, argv, rclcpp::InitOptions(), rclcpp::SignalHandlerOptions::None);
  std::signal(SIGINT, stop); std::signal(SIGTERM, stop);
  // The library loader deliberately outlives EVERY node and callback group.
  auto loader = std::make_unique<pluginlib::ClassLoader<move_group::MoveGroupCapability>>(
      "moveit_ros_move_group", "move_group::MoveGroupCapability");
  {
    auto node = std::make_shared<rclcpp::Node>("move_group",
        rclcpp::NodeOptions().allow_undeclared_parameters(true).automatically_declare_parameters_from_overrides(true));
    if (node->get_namespace() != std::string("/openarm_mcp_planning") ||
        !node->has_parameter("allow_trajectory_execution") ||
        node->get_parameter("allow_trajectory_execution").as_bool() ||
        node->get_parameter("moveit_manage_controllers").as_bool()) return 2;
    moveit_cpp::MoveItCpp::Options options(node);
    options.planning_pipeline_options.pipeline_names = {"ompl"};
    options.planning_pipeline_options.parent_namespace = node->get_effective_namespace() + ".planning_pipelines";
    auto moveit = std::make_shared<moveit_cpp::MoveItCpp>(node, options);
    auto context = std::make_shared<move_group::MoveGroupContext>(moveit, "ompl", false, false);
    std::vector<move_group::MoveGroupCapabilityPtr> capabilities;
    // A closed service-only allowlist. No execution/action capability is loaded.
    for (const auto* name : {"move_group/MoveGroupKinematicsService", "move_group/MoveGroupPlanService",
         "move_group/MoveGroupStateValidationService", "move_group/MoveGroupGetPlanningSceneService",
         "move_group/ApplyPlanningSceneService", "move_group/MoveGroupCartesianPathService"}) {
      move_group::MoveGroupCapabilityPtr cap = loader->createUniqueInstance(name);
      cap->setContext(context); cap->initialize(); capabilities.push_back(std::move(cap));
    }
    {
      rclcpp::executors::MultiThreadedExecutor executor;
      executor.add_node(node);
      std::thread spin([&] { executor.spin(); });
      std::cout << "PRIVATE_PLANNER_READY" << std::endl;
      while (!stop_requested && rclcpp::ok()) std::this_thread::sleep_for(std::chrono::milliseconds(50));
      executor.cancel(); spin.join(); executor.remove_node(node);
    }
    capabilities.clear(); context.reset(); moveit.reset();
    // node and all its retained callbacks are destroyed before loader, with ROS
    // context still valid; no _exit(), dlclose shim or ignored crash status.
    node.reset();
  }
  loader.reset();
  rclcpp::shutdown();
  std::cout << "PRIVATE_PLANNER_CLEAN_EXIT" << std::endl;
  return 0;
}
