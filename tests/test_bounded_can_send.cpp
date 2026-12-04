#include "openarm/canbus/bounded_send.hpp"
#include <stdexcept>
#include <iostream>

void require(bool condition) {
    if (!condition) throw std::runtime_error("bounded CAN send check failed");
}

int main() {
    using openarm::canbus::bounded_send;
    long clock = 0;
    auto now = [&]() { return clock; };
    auto pause = [&]() { clock += 20; };
    auto ok = bounded_send(72, []() -> long { return 72; }, now, pause);
    require(ok.success && ok.attempts == 1);
    int calls = 0;
    auto recovered = bounded_send(72, [&]() -> long {
        if (++calls < 3) { errno = ENOBUFS; return -1; }
        return 72;
    }, now, pause);
    require(recovered.success && calls == 3 && recovered.transient_failures == 2);
    require(recovered.last_transient_error == ENOBUFS);
    auto full = bounded_send(72, []() -> long { errno = ENOBUFS; return -1; }, now, pause);
    require(!full.success && full.attempts == 3 && full.error == ENOBUFS);
    auto fatal = bounded_send(72, []() -> long { errno = ENETDOWN; return -1; }, now, pause);
    require(!fatal.success && fatal.attempts == 1 && fatal.error == ENETDOWN);
    auto partial = bounded_send(72, []() -> long { return 8; }, now, pause);
    require(!partial.success && partial.attempts == 1 && partial.error == EIO);
    auto late = bounded_send(72, []() -> long { errno = EAGAIN; return -1; }, now,
                            [&]() { clock += 1000; });
    require(!late.success && late.attempts == 1);
    auto interrupted = bounded_send(72, []() -> long { errno = EINTR; return -1; }, now, pause);
    require(!interrupted.success && interrupted.attempts == 3);
    std::cout << "7 bounded send checks passed; no CAN device accessed\n";
}
