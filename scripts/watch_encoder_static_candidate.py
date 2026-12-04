"""Independent passive watcher for the sealed candidate; never sends CAN.

Requires the exact candidate plugin mapped by the supplied live process.
Writes every raw frame before interpretation; preserves failures in outcome.
This supplements, rather than replaces, the existing startup/hold checks.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import struct
import time

from analyze_mit_tracking_offline import decode_command, decode_feedback

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('encoder_observer', ROOT / 'generated/mit_encoder_demux_offline_20261109/observer_demux.py')
OBS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OBS)
KP = [540, 540, 495, 475, 108, 163, 108]
KD = [2293, 2129, 1638, 1474, 655, 573, 491]


class StaticWatch:
    def __init__(self):
        self.commands = {}
        self.feedback = {}
        self.first_commands = {}
        self.extrema = {}
        self.fault = None

    def fail(self, reason):
        self.fault = self.fault or reason

    def feed(self, ident, data, t):
        if len(data) != 8:
            return
        if 1 <= ident <= 8:
            if data[:7] == b'\xff' * 7:
                self.fail('motor_special_command_during_static_watch')
                return
            codes = (int.from_bytes(data[:2], 'big'), (data[3] & 15)*256+data[4],
                     data[5]*16+(data[6] >> 4), data[2]*16+(data[3] >> 4))
            if ident <= 7 and codes[1:] != (KP[ident-1], KD[ident-1], 2047):
                self.fail('unexpected_joint_gains_or_velocity_reference')
            self.first_commands.setdefault(ident, codes)
            if codes != self.first_commands[ident]:
                self.fail('reference_or_gain_changed')
            self.commands[ident] = (t, codes)
        if OBS.classify_reply(ident, data) == 'feedback':
            j = ident - 16
            if data[0] >> 4 != 1:
                self.fail('motor_not_enabled')
            code = int.from_bytes(data[1:3], 'big')
            low, high = self.extrema.get(j, (code, code))
            self.extrema[j] = min(low, code), max(high, code)
            self.feedback[j] = (t, code)
            if j <= 7 and (self.extrema[j][1]-self.extrema[j][0])*25/65535 >= .003:
                self.fail('stationary_position_span_exceeded')
            if j in self.commands and j <= 7 and abs(code-self.commands[j][1][0])*25/65535 > .06:
                self.fail('reference_error_exceeded')

    def check_fresh(self, t):
        if set(self.commands) != set(range(1, 9)) or set(self.feedback) != set(range(1, 9)):
            self.fail('incomplete_eight_motor_stream')
        elif any(t-row[0] > .1 for row in list(self.commands.values())+list(self.feedback.values())):
            self.fail('command_or_feedback_stale')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--duration', type=float, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.duration <= 30:
        parser.error('Bounded duration must be 1..30 seconds')
    manifest = json.loads(args.manifest.read_text())
    assert manifest['purpose'] == 'encoder_demux_static_candidate'
    for item in manifest['sealed_files']:
        assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest() == item['sha256'], item['path']
    loaded = Path(f'/proc/{args.pid}/maps').read_text()
    assert str(Path(manifest['library']).resolve()) in loaded, 'Exact candidate must be loaded'
    args.output_dir.mkdir(exist_ok=False)
    watch = StaticWatch()
    # Functional association ceiling; the existing .1s freshness gate remains
    # independent. This watcher does not schedule or authorize any requests.
    session = OBS.EncoderSession(.1, .1)
    outcome = dict(passive_only=True, hardware_commands_sent=0, pid=args.pid,
                   read_loop_completed=False, fault=None)
    try:
        with (args.output_dir/'raw_can.jsonl').open('x') as raw, socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
            bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
            bus.bind(('can0',))
            bus.settimeout(.01)
            start = time.monotonic()
            while time.monotonic()-start < args.duration:
                packet = None
                try:
                    packet = bus.recv(72)
                except socket.timeout:
                    pass
                now = time.monotonic()
                if packet:
                    ident, size = struct.unpack_from('=IB', packet)
                    flags = ident & 0xe0000000
                    data = packet[8:8+size]
                    row = dict(t=now, wall_ns=time.time_ns(), id=ident & 0x1fffffff, data=data.hex(), can_flags=flags)
                    raw.write(json.dumps(row)+'\n')
                    if flags:
                        raise RuntimeError('Unexpected CAN flags/error frame')
                    watch.feed(row['id'], data, now)
                    session.feed(row['id'], data, now)
                else:
                    session.check_time(now)
                # Initial stream acquisition is bounded; no query is issued here.
                if now-start >= .1:
                    watch.check_fresh(now)
                if watch.fault or session.fault:
                    raise RuntimeError(watch.fault or session.fault)
            watch.check_fresh(time.monotonic())
            if watch.fault:
                raise RuntimeError(watch.fault)
            outcome['read_loop_completed'] = True
    except Exception as exc:
        outcome['fault'] = str(exc)
    finally:
        outcome['association'] = session.finish(time.monotonic())
        outcome['stationary_extrema_codes'] = watch.extrema
        outcome['static_watch_passed'] = outcome['read_loop_completed'] and outcome['fault'] is None
        outcome['fourteen_read_validation_passed'] = outcome['static_watch_passed'] and outcome['association']['complete']
        (args.output_dir/'outcome.json').write_text(json.dumps(outcome, indent=2)+'\n')
        print(json.dumps({k: v for k, v in outcome.items() if k != 'association'}, indent=2))


if __name__ == '__main__':
    main()
