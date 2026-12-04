#!/usr/bin/env python3
"""Passive SocketCAN audit. Never sends frames or changes interface settings."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import socket
import struct
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", choices=("can0", "can1"), default="can0")
    parser.add_argument("--seconds", type=float, default=10.)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 30 or args.output.exists():
        parser.error("Choose 1..30 seconds and a new output path")
    observed = defaultdict(list)
    status = defaultdict(set)
    drops = 0
    truncated = 0
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as sock:
        sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4*1024*1024)
        sock.setsockopt(socket.SOL_SOCKET, 40, 1)  # Linux SO_RXQ_OVFL.
        sock.bind((args.interface,))
        sock.settimeout(.1)
        buffer_size = sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        started = time.monotonic()
        while time.monotonic()-started < args.seconds:
            try:
                frame, ancillary, flags, _ = sock.recvmsg(72, 128)
            except socket.timeout:
                continue
            truncated += bool(flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC))
            for level, kind, value in ancillary:
                if level == socket.SOL_SOCKET and kind == 40:
                    drops = struct.unpack("=I", value[:4])[0]
            if len(frame) < 16:
                continue
            can_id = struct.unpack_from("=I", frame)[0] & 0x1fffffff
            if frame[4] != 8:
                continue
            observed[can_id].append(time.monotonic()-started)
            if 0x11 <= can_id <= 0x18:
                status[can_id].add(frame[8] >> 4)
        elapsed = time.monotonic()-started
    frames = {}
    for can_id, times in sorted(observed.items()):
        gaps = [b-a for a, b in zip(times, times[1:])]
        frames[hex(can_id)] = {
            "count": len(times), "rate_hz": len(times)/elapsed,
            "max_observed_gap_sec": max(gaps, default=None),
            "timestamps_monotonic_relative_sec": times,
            "motor_status_codes": sorted(status[can_id]),
        }
    report = {"passive_only": True, "interface": args.interface,
              "elapsed_sec": elapsed, "socket_receive_buffer_bytes": buffer_size,
              "observer_dropped_frames": drops, "truncated_reads": truncated,
              "frames": frames,
              "interpretation": "SocketCAN observation is not proof of actuator execution. "
              "Host timestamp gaps include observer scheduling. Zero observer drops does "
              "not exclude upstream losses or explain their cause."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as file:
        json.dump(report, file, indent=2)
    print(json.dumps({**report, "frames": {key: {k:v for k,v in value.items()
          if not k.startswith("timestamps")} for key,value in frames.items()}}, indent=2))


if __name__ == "__main__":
    main()
