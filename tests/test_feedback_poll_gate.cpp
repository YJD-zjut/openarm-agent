#include "openarm_hardware/feedback_poll_gate.hpp"
#include <stdexcept>
#include <iostream>

int main() {
  using openarm_hardware::FeedbackPollGate;
  using namespace std::chrono;
  FeedbackPollGate gate;
  auto start=FeedbackPollGate::Clock::time_point{};
  auto require=[](bool value) {
    if (!value) throw std::runtime_error("feedback poll gate regression");
  };
  require(!gate.due(start,false));
  require(gate.due(start,true));
  require(!gate.due(start+milliseconds(99),true));
  require(gate.due(start+milliseconds(100),true));
  require(!gate.due(start+milliseconds(200),false));
  require(gate.due(start+milliseconds(201),true));
  for (int i=202;i<301;++i) require(!gate.due(start+milliseconds(i),true));
  require(gate.due(start+milliseconds(301),true));
  std::cout << "feedback fallback rate-limit checks passed\n";
}
