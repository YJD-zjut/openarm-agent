"""Passive CAN feedback with kernel timestamps; never sends motor commands."""
import math
import socket
import struct
import time


class FeedbackCache:
    def __init__(self, max_age=.2, max_temperature=65):
        self.max_age = max_age
        self.max_temperature = max_temperature
        self.rows = {}

    def ingest(self, ident, data, stamp):
        if not 0x11 <= ident <= 0x18:
            return
        motor = ident - 0x10
        if len(data) != 8 or data[0] & 15 != motor or not math.isfinite(stamp):
            raise RuntimeError('Malformed timestamped motor feedback')
        previous = self.rows.get(motor)
        if previous is not None and stamp <= previous['stamp']:
            raise RuntimeError('Non-increasing motor feedback timestamp')
        vmax = 45 if motor <= 2 else 10 if motor <= 4 else 30
        tmax = 54 if motor <= 2 else 28 if motor <= 4 else 10
        self.rows[motor] = {
            'stamp': stamp, 'state': data[0] >> 4,
            'position': int.from_bytes(data[1:3], 'big') * 25 / 65535 - 12.5,
            'velocity': ((data[3] << 4) | (data[4] >> 4)) * 2*vmax/4095-vmax,
            'effort': (((data[4] & 15) << 8) | data[5]) * 2*tmax/4095-tmax,
            'temperature': max(data[6:8])}

    def require(self, identity, now, enabled=True):
        # Calibration identity 7 is gripper motor 8, not J1 motor 1.
        motor = int(identity) + 1
        row = self.rows.get(motor)
        if row is None or not 0 <= now-row['stamp'] <= self.max_age:
            raise RuntimeError('Motor feedback missing, stale or clock discontinuity')
        if row['state'] != (1 if enabled else 0):
            raise RuntimeError('Unexpected motor enable/fault state')
        if row['temperature'] >= self.max_temperature:
            raise RuntimeError('Motor temperature limit reached')
        return dict(row)


class PassiveCANFeedback:
    """Explicitly opened by a future reviewed executor; no transmit API."""
    SO_TIMESTAMPNS = 35  # Linux SO_TIMESTAMPNS_OLD, native timespec.

    def __init__(self, interface):
        self.cache = FeedbackCache()
        self.sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        try:
            self.sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            self.sock.setsockopt(socket.SOL_SOCKET, self.SO_TIMESTAMPNS, 1)
            self.sock.bind((interface,))
            self.sock.setblocking(False)
        except Exception:
            self.sock.close()
            raise

    def poll(self):
        for _ in range(256):
            try:
                packet, ancillary, flags, _ = self.sock.recvmsg(72, 128)
            except BlockingIOError:
                return
            if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
                raise RuntimeError('Truncated CAN feedback/timestamp')
            timestamps = [value for level, kind, value in ancillary
                          if level == socket.SOL_SOCKET and kind == self.SO_TIMESTAMPNS]
            if len(timestamps) != 1 or len(timestamps[0]) != struct.calcsize('@ll'):
                raise RuntimeError('Kernel CAN timestamp unavailable')
            seconds, nanos = struct.unpack('@ll', timestamps[0])
            ident, size = struct.unpack_from('=IB', packet)
            if ident & 0x60000000:
                raise RuntimeError('CAN error or remote frame during calibration')
            self.cache.ingest(ident & 0x1fffffff, packet[8:8+size], seconds+nanos/1e9)
        raise RuntimeError('CAN receive backlog exceeds bounded drain')

    def require_all(self, enabled=True):
        self.poll()
        now = time.time()
        return [self.cache.require(j, now, enabled) for j in range(8)]

    def close(self):
        self.sock.close()
