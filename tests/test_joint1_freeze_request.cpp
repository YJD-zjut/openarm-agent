#include "openarm_hardware/joint1_freeze_request.hpp"
#include <stdexcept>
#include <iostream>

void require(bool value) {
  if (!value) throw std::runtime_error("J1 request mailbox regression");
}

int main() {
  using Box = openarm_hardware::Joint1FreezeRequest;
  Box box;
  const uint64_t t = 1000000000;
  require(box.queue(true,t) == 0);
  box.ready_at(t,true);
  require(box.queue(true,t+101000000) == 0);
  const auto id = box.queue(true,t+10000000);
  require(id != 0);
  require(box.queue(false,t+20000000) == 0);
  const auto token = box.take();
  require(Box::request_id(token) == id && (token & 1));
  require(!Box::expired(token,t+50000000));
  require(Box::expired(token,t+111000000));
  require(box.take() == 0);
  require(box.queue(false,t+20000000) != 0);
  require(!(box.take() & 1));
  box.ready_at(t,false);
  require(box.queue(true,t) == 0);
  // Request timestamp wraps every 2^31 milliseconds; age remains bounded.
  const uint64_t wrap = (uint64_t(1) << 31)*1000000;
  box.ready_at(wrap-10000000,true);
  require(box.queue(true,wrap-10000000) != 0);
  const auto wrapped = box.take();
  require(!Box::expired(wrapped,wrap+10000000));
  std::cout << "PASS: default unavailable, single outstanding ID, control-loop expiry, timestamp wrap\n";
}
