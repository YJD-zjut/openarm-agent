#!/usr/bin/env python3
"""Guarded stock OpenArm wrist calibration; defaults to a hardware-free preview."""
from __future__ import annotations

import argparse
import fcntl
import json
import math
import os
import select
import signal
import subprocess
import sys
import termios
import time
import tty
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from calibration.guarded_homing import GuardedHoming, HomingFault, JointProfile, verify_zero_write


def load_config(path, selected, lower_reference_only=False):
    cfg = yaml.safe_load(path.read_text())['joint_zero_calibration']
    if cfg['arm_side'] != 'right_arm' or cfg['can_interface'] != 'can0':
        raise ValueError('This validated profile is for right_arm/can0 only')
    if len(selected) != len(set(selected)):
        raise ValueError('Repeated joint selection')
    profiles = []
    for name in selected:
        values = cfg['joints'].get(name)
        diagnostic_j4 = lower_reference_only and selected == ['J4'] and name == 'J4'
        if values is None or (not values.get('enabled') and not diagnostic_j4):
            raise ValueError(f'{name} unavailable: {(values or {}).get("reason", "unknown joint")}')
        profiles.append(JointProfile.from_config(name, {**cfg['defaults'], **values}))
    if not profiles:
        raise ValueError('At least one joint required')
    if not 10 <= cfg['control_rate_hz'] <= 100:
        raise ValueError('Control rate outside validated range')
    for key in ('hold_kp', 'hold_kd', 'gravity_torque_limit_nm'):
        if len(cfg[key]) != 7 or any(not math.isfinite(v) or v <= 0 for v in cfg[key]):
            raise ValueError(f'Invalid {key}')
    for profile in profiles:
        if cfg['search_kp'] * profile.lead <= profile.contact_torque:
            raise ValueError('Search gain/lead cannot reach contact threshold')
    for key in ('move_kp', 'move_kd', 'search_kp', 'search_kd'):
        value = cfg.get(key, cfg['search_kp'] if key.endswith('kp') else cfg['search_kd'])
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f'Invalid {key}')
    for profile in profiles:
        if cfg.get('move_kp', cfg['search_kp']) * profile.lead >= profile.torque_abort:
            raise ValueError('Move gain/lead exceeds selected torque abort threshold')
        overrides = cfg['joints'][f'J{profile.index+1}']
        for phase in ('move', 'search'):
            for suffix in ('kp', 'kd'):
                key = phase + '_' + suffix
                value = overrides.get(key, cfg.get(key, cfg['search_' + suffix]))
                if not math.isfinite(value) or value <= 0:
                    raise ValueError(f'Invalid joint override {key}')
                if suffix == 'kp' and value * profile.lead >= profile.torque_abort:
                    raise ValueError('Joint gain/lead exceeds torque abort threshold')
    return cfg, profiles


def reject_other_writers():
    result = subprocess.run(['ps', '-eo', 'pid=,comm=,args='],
                            capture_output=True, text=True, check=True)
    conflicts = []
    for line in result.stdout.splitlines():
        pieces = line.strip().split(None, 2)
        if len(pieces) != 3 or int(pieces[0]) == os.getpid():
            continue
        pid, comm, args = pieces
        if (comm == 'gravity_comp' or comm.startswith('ros2_control') or
                ('python' in comm and any(name in args for name in
                 ('leader_follower_teleop.py', 'run_tcp_leader_follower.py',
                  'guarded_zero_calibration.py', 'zero_position_calibration.py')))):
            conflicts.append(f'PID {pid}: {comm}')
    if conflicts:
        raise HomingFault('Another CAN writer is running: ' + ', '.join(conflicts))


class SessionLog:
    def __init__(self, path, selected, cfg):
        self.path = path
        self.started = time.monotonic()
        self.last_seek = 0
        self.last_flush = 0
        self.data = {'started_at': datetime.now().isoformat(), 'joints': selected,
                     'configuration': cfg, 'events': [], 'results': {},
                     'motor_zero_writes': [], 'hardware_validated': False}
        if path.exists():
            raise ValueError('Refusing to overwrite an existing calibration session')
        self.save()

    def event(self, name, **details):
        now = time.monotonic()
        if name == 'seek' and now - self.last_seek < .1:
            return
        if name == 'seek':
            self.last_seek = now
        self.data['events'].append({'t_sec': now - self.started, 'event': name, **details})
        if name != 'seek' or now - self.last_flush >= 1:
            self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.data, indent=2) + '\n')
        temporary.replace(self.path)
        self.last_flush = time.monotonic()


class Keys:
    def __enter__(self):
        if not sys.stdin.isatty():
            raise ValueError('Real calibration requires an interactive terminal')
        self.old = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())
        return self

    def __exit__(self, *_):
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old)

    def read(self):
        return sys.stdin.read(1).lower() if select.select([sys.stdin], [], [], 0)[0] else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/joint_zero_calibration.yaml')
    parser.add_argument('--joints', nargs='+', default=['J5'])
    parser.add_argument('--lower-reference-only', action='store_true',
                        help='J4 repeated lower-reference diagnostic; never writes zero')
    parser.add_argument('--lower-reference-zero', action='store_true',
                        help='J4 zero at verified lower reference; requires --write-zero')
    parser.add_argument('--canport', '--can-interface', default='can0')
    parser.add_argument('--arm-side', default='right_arm')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--dry-run', action='store_true')
    parser.add_argument('--write-zero', action='store_true',
                        help='Allow keyboard w after automatic zero-pose verification')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.lower_reference_only and (args.joints != ['J4'] or args.write_zero):
        parser.error('--lower-reference-only requires --joints J4 and forbids --write-zero')
    if args.lower_reference_zero and (args.joints != ['J4'] or not args.write_zero or args.lower_reference_only):
        parser.error('--lower-reference-zero requires --joints J4 --write-zero and excludes measurement-only')
    cfg, profiles = load_config(args.config, args.joints, args.lower_reference_only or args.lower_reference_zero)
    if args.canport != cfg['can_interface'] or args.arm_side != cfg['arm_side']:
        parser.error('CAN/arm role differs from configured profile')
    preview = {'hardware_commands': False, 'selected_joints': args.joints,
               'stages': ['hold_measured_pose', 'backoff', 'first_stop_twice',
                          'opposite_stop_twice', 'check_repeat_and_span',
                          'move_to_computed_zero', 'verify_stationary_zero',
                          'optional_selected_motor_zero_write', 'continuous_hold'],
               'write_zero_allowed': args.write_zero,
               'disabled_profiles': {j: v.get('reason') for j, v in cfg['joints'].items()
                                     if not v.get('enabled')},
               'profiles': [dict(p.__dict__) for p in profiles]}
    if args.lower_reference_only:
        preview['stages'] = ['hold_measured_pose', 'check_near_straight_start',
                             'lower_stop_twice', 'check_repeat', 'backoff_and_hold']
        preview['measurement_only'] = True
    if args.lower_reference_zero:
        preview['stages'] = ['hold_measured_pose', 'check_near_straight_start',
                             'lower_stop_twice', 'backoff', 'final_reference_contact',
                             'verify_stationary_zero', 'optional_selected_motor_zero_write',
                             'continuous_hold']
    if not args.execute:
        print(json.dumps(preview, indent=2))
        return 0
    if not sys.stdin.isatty():
        parser.error('--execute needs an interactive terminal')
    reject_other_writers()
    lock = open('/tmp/openarm_can0_zero_calibration.lock', 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    from calibration.homing_hardware import HardwareRig
    output = args.output or ROOT / 'logs' / f'joint_zero_{datetime.now():%Y%m%d_%H%M%S}_{os.getpid()}.json'
    log = SessionLog(output, args.joints, cfg)
    period = 1 / cfg['control_rate_hz']
    pending = None
    next_joint = 0
    busy = False
    rig = None
    queued = []
    fault_message = None
    with Keys() as keys:
        def poll():
            key = keys.read()
            if key in (' ', 'q', '\x1b'):
                if rig is not None:
                    rig.cancelled = True
            elif key == 'd' and busy:
                rig.cancelled = True
                queued.append('d')
            elif key is not None and not busy:
                queued.append(key)

        def interrupt(*_):
            if rig is not None:
                rig.cancelled = True

        signal.signal(signal.SIGINT, interrupt)
        signal.signal(signal.SIGTERM, interrupt)
        rig = HardwareRig(args.canport, cfg, ROOT / cfg['gravity_urdf'], log.event, poll)
        engine = GuardedHoming(rig, period=period,
                               feedback_timeout=cfg['feedback_timeout_sec'],
                               stationary_joint_tolerance=math.radians(cfg['stationary_joint_tolerance_deg']))
        print(f'ARMED / HOLDING. Session: {output}', flush=True)
        print('s: measure next joint | SPACE/q/ESC/Ctrl+C: stop motion and hold', flush=True)
        print('w: write verified selected zero (only with --write-zero)', flush=True)
        print('d: disable and exit ONLY when arm is supported', flush=True)
        print('Before s: empty gripper, wrist clear of table/robot/cables, keep arm supported.', flush=True)
        last_display = 0
        while True:
            try:
                state = rig.tick(period)
                if fault_message is not None:
                    print('Feedback recovered; holding. Press s to retry measurement.', flush=True)
                    fault_message = None
                if time.monotonic() - last_display > 1:
                    print('HOLD degrees=' + str([round(math.degrees(q), 2) for q in state.position]), flush=True)
                    last_display = time.monotonic()
                key = queued.pop(0) if queued else None
                if key == 'd':
                    rig.disable_and_close()
                    log.event('operator_disabled_supported_arm')
                    return 0
                if key == 's':
                    if next_joint >= len(profiles):
                        print('All selected measurements completed; holding.', flush=True)
                        continue
                    profile = profiles[next_joint]
                    pending = None
                    busy = True
                    rig.active = profile.index
                    print(f'MEASURING J{profile.index+1}', flush=True)
                    if args.lower_reference_only:
                        result = engine.measure_lower_reference(profile)
                    elif args.lower_reference_zero:
                        result = engine.calibrate_lower_reference(profile)
                    else:
                        result = engine.run(profile)
                    pending = None if args.lower_reference_only else (profile, result)
                    log.data['results'][result['joint']] = result
                    log.save()
                    next_joint += 1
                    if args.lower_reference_only:
                        print(f'REFERENCE MEASURED J4: candidate '
                              f'{math.degrees(result["encoder_zero_candidate_rad"]):+.3f} deg; '
                              'measurement only, no zero write. Backed off and holding.', flush=True)
                    else:
                        print(f'ZERO READY {result["joint"]}: encoder zero '
                              f'{math.degrees(result["encoder_zero_rad"]):+.3f} deg. Holding.', flush=True)
                elif key == 'w':
                    if not args.write_zero or pending is None:
                        print('Zero write unavailable; no verified pending joint or flag missing.', flush=True)
                        continue
                    profile, result = pending
                    busy = True
                    state = engine.stationary_feedback()
                    verify_zero_write(result, state, profile)
                    log.data['motor_zero_writes'].append({'joint': result['joint'],
                                                         'status': 'requested_not_yet_verified'})
                    log.save()
                    rig.write_zero(profile.index, result['encoder_zero_rad'])
                    rig.active = None
                    result['motor_zero_written'] = True
                    log.data['motor_zero_writes'][-1]['status'] = 'feedback_verified'
                    log.save()
                    pending = None
                    print('Selected motor zero written and verified; holding.', flush=True)
            except Exception as exc:
                pending = None
                disable_requested = 'd' in queued
                queued.clear()
                rig.hold_last()
                if disable_requested:
                    rig.disable_and_close()
                    log.event('operator_disabled_supported_arm_during_motion')
                    return 1
                if str(exc) != fault_message:
                    fault_message = str(exc)
                    log.event('paused_fault', reason=str(exc))
                    print(f'PAUSED / HOLD: {exc}. No pending zero write.', flush=True)
                try:
                    rig.fault_hold(period)
                except Exception as hold_error:
                    print(f'HOLD command failed: {hold_error}; support arm and use d.', flush=True)
                    time.sleep(period)
                # d must remain available even if feedback does not recover.
                poll()
                if 'd' in queued:
                    rig.disable_and_close()
                    log.event('operator_disabled_supported_arm_after_fault')
                    return 1
            finally:
                busy = False


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, HomingFault, BlockingIOError) as exc:
        print(f'Calibration refused: {exc}', file=sys.stderr)
        raise SystemExit(2)
