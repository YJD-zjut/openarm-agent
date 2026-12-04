cmake_minimum_required(VERSION 3.16)
project(openarm_cartesian_point_final LANGUAGES CXX)

# colcon workspace install prefix (openarm_can lives here)
list(APPEND CMAKE_PREFIX_PATH "$ENV{HOME}/ros2_ws/install")

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(kdl_parser REQUIRED)
find_package(eigen3_cmake_module REQUIRED)
find_package(Eigen3 REQUIRED)
find_package(orocos_kdl REQUIRED)
find_package(urdfdom REQUIRED)

# Reuse the already-validated KDL/payload model and upstream Dynamics implementation;
# V10.2 source files themselves are not modified.
set(ROS2_WS "$ENV{HOME}/ros2_ws")
set(V10_DIR "${ROS2_WS}/experiments/openarm_home_hold_ppo_v10_2_final")
set(DYNAMICS_ROOT "${ROS2_WS}/third_party/openarm_kdl_gravity_compare_final/local_src")
set(DYNAMICS_CPP "${DYNAMICS_ROOT}/controller/dynamics.cpp")
if(NOT EXISTS "${V10_DIR}/gravity_model_final.hpp")
  message(FATAL_ERROR "Missing shared gravity_model_final.hpp: ${V10_DIR}")
endif()
if(NOT EXISTS "${DYNAMICS_CPP}")
  message(FATAL_ERROR "Missing Dynamics source: ${DYNAMICS_CPP}")
endif()

function(add_home_program target source)
  add_executable(${target} ${source} "${DYNAMICS_CPP}")
  target_include_directories(${target} PRIVATE
    "${V10_DIR}"
    "${DYNAMICS_ROOT}"
    "${DYNAMICS_ROOT}/controller"
    ${kdl_parser_INCLUDE_DIRS}
    ${orocos_kdl_INCLUDE_DIRS}
    ${urdfdom_INCLUDE_DIRS}
    ${EIGEN3_INCLUDE_DIRS}
  )
  target_link_libraries(${target} PRIVATE Eigen3::Eigen)
  if(TARGET kdl_parser::kdl_parser)
    target_link_libraries(${target} PRIVATE kdl_parser::kdl_parser)
  else()
    target_link_libraries(${target} PRIVATE ${kdl_parser_LIBRARIES})
  endif()
  if(TARGET orocos-kdl)
    target_link_libraries(${target} PRIVATE orocos-kdl)
  elseif(TARGET orocos_kdl::orocos_kdl)
    target_link_libraries(${target} PRIVATE orocos_kdl::orocos_kdl)
  else()
    target_link_libraries(${target} PRIVATE ${orocos_kdl_LIBRARIES})
  endif()
  if(TARGET urdfdom::urdfdom_model)
    target_link_libraries(${target} PRIVATE urdfdom::urdfdom_model)
  elseif(TARGET urdfdom::urdfdom_headers)
    target_link_libraries(${target} PRIVATE urdfdom::urdfdom_headers)
  else()
    target_link_libraries(${target} PRIVATE ${urdfdom_LIBRARIES})
  endif()
  # OpenArm CAN: installed colcon package -> pkg-config -> raw path search
  find_package(OpenArmCAN QUIET CONFIG)
  if(TARGET OpenArmCAN::openarm_can)
    target_link_libraries(${target} PRIVATE OpenArmCAN::openarm_can)
  else()
    find_package(PkgConfig QUIET)
    if(PkgConfig_FOUND)
      pkg_check_modules(OPENARM_CAN QUIET IMPORTED_TARGET openarm-can)
    endif()
    if(TARGET PkgConfig::OPENARM_CAN)
      target_link_libraries(${target} PRIVATE PkgConfig::OPENARM_CAN)
    else()
      find_path(OPENARM_CAN_INCLUDE_DIR NAMES openarm/can/socket/openarm.hpp
        HINTS "$ENV{HOME}/ros2_ws/install/openarm_can/include")
      find_library(OPENARM_CAN_LIBRARY NAMES openarm_can openarm-can
        HINTS "$ENV{HOME}/ros2_ws/install/openarm_can/lib")
      if(NOT OPENARM_CAN_INCLUDE_DIR OR NOT OPENARM_CAN_LIBRARY)
        message(FATAL_ERROR "OpenArm CAN C++ library missing. Set CMAKE_PREFIX_PATH to its installed prefix.")
      endif()
      target_include_directories(${target} PRIVATE "${OPENARM_CAN_INCLUDE_DIR}")
      target_link_libraries(${target} PRIVATE "${OPENARM_CAN_LIBRARY}")
    endif()
  endif()
  target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic)
endfunction()


add_home_program(openarm_cartesian_point_final main.cpp)
