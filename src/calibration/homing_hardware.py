"""Exclusive SDK control with independently timestamped CAN feedback."""
from __future__ import annotations

import math
import socket
import struct
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from calibration.guarded_homing import Feedback, HomingFault


def make_gravity_chain(path: Path):
    import PyKDL as kdl
    from scipy.spatial.transform import Rotation
    robot = ET.parse(path).getroot()
    parents = {j.find('child').get('link'): j for j in robot.findall('joint')}
    links = {link.get('name'): link for link in robot.findall('link')}
    pending = []
    name = 'openarm_right_hand'
    while name != 'openarm_body_link0':
        j = parents[name]
        pending.append(j)
        name = j.find('parent').get('link')
    chain = kdl.Chain()
    for j in reversed(pending):
        origin = j.find('origin')
        xyz = [float(v) for v in origin.get('xyz', '0 0 0').split()]
        rpy = [float(v) for v in origin.get('rpy', '0 0 0').split()]
        frame = kdl.Frame(kdl.Rotation.RPY(*rpy), kdl.Vector(*xyz))
        if j.get('type') == 'fixed':
            joint = kdl.Joint(j.get('name'), kdl.Joint.Fixed)
        elif j.get('type') == 'revolute':
            axis = kdl.Vector(*[float(v) for v in j.find('axis').get('xyz').split()])
            joint = kdl.Joint(j.get('name'), frame.p, frame.M * axis, kdl.Joint.RotAxis)
        else:
            raise ValueError('Unsupported joint in gravity chain')
        child = j.find('child').get('link')
        element = links[child].find('inertial')
        inertia = kdl.RigidBodyInertia()
        if element is not None:
            mass = float(element.find('mass').get('value'))
            io = element.find('origin')
            com = [float(v) for v in io.get('xyz', '0 0 0').split()] if io is not None else [0, 0, 0]
            rotation = Rotation.from_euler('xyz', [float(v) for v in io.get('rpy', '0 0 0').split()]).as_matrix() if io is not None else np.eye(3)
            ii = element.find('inertia')
            tensor = np.array([[float(ii.get('ixx')), float(ii.get('ixy')), float(ii.get('ixz'))],
                               [float(ii.get('ixy')), float(ii.get('iyy')), float(ii.get('iyz'))],
                               [float(ii.get('ixz')), float(ii.get('iyz')), float(ii.get('izz'))]])
            tensor = rotation @ tensor @ rotation.T
            inertia = kdl.RigidBodyInertia(mass, kdl.Vector(*com), kdl.RotationalInertia(
                tensor[0, 0], tensor[1, 1], tensor[2, 2], tensor[0, 1], tensor[0, 2], tensor[1, 2]))
        chain.addSegment(kdl.Segment(child, joint, frame, inertia))
    if chain.getNrOfJoints() != 7:
        raise ValueError('Stock right gravity chain must have seven joints')
    return chain


def decode_feedback(data, motor_id):
    if len(data) != 8 or data[0] & 15 != motor_id:
        raise HomingFault('Malformed motor state')
    vmax = 45 if motor_id <= 2 else 8 if motor_id <= 4 else 30
    tmax = 54 if motor_id <= 2 else 28 if motor_id <= 4 else 10
    q = ((data[1] << 8) | data[2]) * 25 / 65535 - 12.5
    v = ((data[3] << 4) | (data[4] >> 4)) * (2 * vmax) / 4095 - vmax
    tau = (((data[4] & 15) << 8) | data[5]) * (2 * tmax) / 4095 - tmax
    return q, v, tau, data[0] >> 4, max(data[6], data[7])


class HardwareRig:
    def __init__(self, interface, config, gravity_urdf, event, poll_operator):
        import openarm_can as oa
        import PyKDL as kdl
        self.oa = oa
        self.kdl = kdl
        self.config = config
        self.event = event
        self.poll_operator = poll_operator
        self.cancelled = False
        self.cache = {}
        self.targets = None
        self.active = None
        self.motion_phase = 'seek'
        self.disabled = set()
        self.last_state = None
        self.gravity = np.zeros(7)
        self.last_gravity = np.zeros(7)
        self.chain = make_gravity_chain(gravity_urdf)
        self.solver = kdl.ChainDynParam(self.chain, kdl.Vector(0, 0, -9.81))
        self.sock = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self.sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
        self.sock.bind((interface,))
        self.sock.setblocking(False)
        self.arm = oa.OpenArm(interface, True)
        self.arm.init_arm_motors([oa.MotorType.DM8009, oa.MotorType.DM8009,
                                 oa.MotorType.DM4340, oa.MotorType.DM4340,
                                 oa.MotorType.DM4310, oa.MotorType.DM4310, oa.MotorType.DM4310],
                                list(range(1, 8)), list(range(0x11, 0x18)))
        self.arm.init_gripper_motor(oa.MotorType.DM4310, 8, 0x18)
        self.arm.set_callback_mode_all(oa.CallbackMode.STATE)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            self._receive()
            if all(i in self.cache for i in range(1, 9)):
                break
            time.sleep(.02)
        else:
            raise HomingFault('Eight fresh motor replies required; motors were not enabled')
        positions = []
        deadline = time.monotonic() + .4
        while time.monotonic() < deadline:
            self._receive()
            state = self._state()
            positions.append(state.position)
            time.sleep(.02)
        # Raw motor velocity is noisy near rest; verify physical stationarity
        # before enabling instead of trusting a single velocity packet.
        if any(max(q[i] for q in positions) - min(q[i] for q in positions)
               > math.radians(.15) for i in range(7)):
            raise HomingFault('Arm moving; startup refused')
        self.hold(state)
        self.gripper_target = self.cache[8][0]
        self.arm.enable_all()
        self.started = time.monotonic()
        self.event('hardware_enabled_at_measured_pose', positions=state.position)

    def now(self):
        return time.monotonic()

    def _receive(self):
        self.arm.refresh_all()
        self.arm.recv_all()
        count = 0
        while True:
            try:
                packet = self.sock.recv(72)
            except BlockingIOError:
                break
            count += 1
            if count > 256:
                raise HomingFault('CAN receive backlog exceeds bound')
            if len(packet) not in (16, 72):
                continue
            canid = struct.unpack_from('=I', packet)[0]
            if canid & 0xE0000000:
                continue
            if 0x11 <= canid <= 0x18 and packet[4] == 8:
                motor_id = canid - 0x10
                values = decode_feedback(packet[8:16], motor_id)
                if values[3] not in (0, 1):
                    raise HomingFault(f'Motor {motor_id} fault status {values[3]}')
                if values[4] >= self.config['temperature_abort_c']:
                    raise HomingFault(f'Motor {motor_id} too hot')
                self.cache[motor_id] = (*values, time.monotonic())

    def _state(self):
        now = time.monotonic()
        if not all(i in self.cache for i in range(1, 9)):
            raise HomingFault('Missing motor feedback')
        if any(now - self.cache[i][-1] > self.config['feedback_timeout_sec'] for i in range(1, 9)):
            raise HomingFault('CAN motor feedback stale')
        state = Feedback(tuple(self.cache[i][0] for i in range(1, 8)),
                         tuple(self.cache[i][1] for i in range(1, 8)),
                         tuple(self.cache[i][2] for i in range(1, 8)),
                         tuple(now - self.cache[i][-1] for i in range(1, 8)))
        self.last_state = state
        return state

    def _send_hold(self, state, period):
        kdl = self.kdl
        q = kdl.JntArray(7)
        tau = kdl.JntArray(7)
        for i, value in enumerate(state.position):
            q[i] = value
        if self.solver.JntToGravity(q, tau) < 0:
            raise HomingFault('KDL gravity solve failed')
        desired = np.clip([tau[i] for i in range(7)],
                          -np.array(self.config['gravity_torque_limit_nm']),
                          np.array(self.config['gravity_torque_limit_nm']))
        desired *= min(1, max(0, (self.now() - self.started) / 2))
        self.gravity = self.last_gravity + np.clip(desired - self.last_gravity, -period, period)
        self.last_gravity = self.gravity.copy()
        self._write_commands(self.gravity)

    def _write_commands(self, gravity):
        params = []
        for i in range(7):
            phase = 'move' if self.motion_phase == 'move' else 'search'
            joint_config = self.config['joints'].get(f'J{i+1}', {})
            kp = joint_config.get(phase + '_kp', self.config.get(phase + '_kp', self.config['search_kp'])) if i == self.active else self.config['hold_kp'][i]
            kd = joint_config.get(phase + '_kd', self.config.get(phase + '_kd', self.config['search_kd'])) if i == self.active else self.config['hold_kd'][i]
            params.append(self.oa.MITParam(kp, kd, self.targets[i], 0, float(gravity[i])))
        for i, param in enumerate(params):
            if i not in self.disabled:
                self.arm.get_arm().mit_control_one(i, param)
        self.arm.get_gripper().mit_control_one(0, self.oa.MITParam(2, .08, self.gripper_target, 0, 0))

    def tick(self, period):
        self.poll_operator()
        if self.cancelled:
            self.cancelled = False
            raise HomingFault('Operator paused motion')
        self._receive()
        state = self._state()
        self._send_hold(state, period)
        time.sleep(period)
        return state

    def target(self, index, value):
        self.targets[index] = value

    def set_motion_phase(self, phase):
        if phase not in ('move', 'seek'):
            raise ValueError('Unknown homing motion phase')
        self.motion_phase = phase

    def hold(self, state):
        self.targets = list(state.position)
        self.last_state = state

    def hold_last(self):
        self.active = None
        if self.last_state is not None:
            self.targets = list(self.last_state.position)

    def fault_hold(self, period):
        self.hold_last()
        if self.last_state is not None:
            self._write_commands(self.last_gravity)
        time.sleep(period)

    def contact_effort(self, index, state):
        return state.torque[index] - float(self.gravity[index])

    def special(self, index, suffix):
        data = b'\xff' * 7 + bytes([suffix])
        self.sock.send(struct.pack('=IBB2x64s', index + 1, 8, 1, data))

    def write_zero(self, index, expected):
        # Other joints remain actively held while only the selected motor is disabled.
        self.disabled.add(index)
        self.special(index, 0xFD)
        deadline = self.now() + .2
        while self.now() < deadline:
            state = self.tick(.02)
            if abs(state.position[index] - expected) > math.radians(.3):
                raise HomingFault('Selected joint drifted after disable; zero write refused')
        self._receive()
        self.event('motor_zero_command_pending', joint=index + 1)
        self.special(index, 0xFE)
        self.cache.pop(index + 1, None)
        deadline = self.now() + 1
        while self.now() < deadline:
            self._receive()
            if index + 1 in self.cache and abs(self.cache[index + 1][0]) < math.radians(.2):
                self.targets[index] = self.cache[index + 1][0]
                self.special(index, 0xFC)
                self.disabled.remove(index)
                self.event('motor_zero_feedback_verified', joint=index + 1)
                return
            if self.last_state is not None:
                self._send_hold(self.last_state, .02)
            time.sleep(.02)
        raise HomingFault('Zero command sent but confirmation failed; selected motor remains disabled')

    def disable_and_close(self):
        self.arm.disable_all()
        self.sock.close()
