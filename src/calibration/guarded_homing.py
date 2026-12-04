"""Bounded joint homing logic, independent of CAN and operator input."""
from __future__ import annotations

import math
from dataclasses import dataclass


class HomingFault(RuntimeError):
    pass


@dataclass(frozen=True)
class Feedback:
    position: tuple[float, ...]
    velocity: tuple[float, ...]
    torque: tuple[float, ...]
    age: tuple[float, ...]


@dataclass(frozen=True)
class JointProfile:
    index: int
    reference_lower: float
    reference_upper: float
    speed: float
    timeout: float
    max_offset: float
    lead: float
    backoff: float
    contact_torque: float
    torque_abort: float
    contact_time: float
    contact_velocity: float
    repeat_tolerance: float
    span_tolerance: float
    settle_tolerance: float

    @classmethod
    def from_config(cls, name, values):
        if name not in [f'J{i}' for i in range(1, 8)]:
            raise ValueError('Arm joint name must be J1 through J7')
        deg = math.radians
        p = cls(int(name[1:]) - 1, deg(values['reference_lower_deg']),
                deg(values['reference_upper_deg']), deg(values['speed_deg_s']),
                float(values['timeout_sec']), deg(values['max_zero_error_deg']),
                deg(values['max_command_lead_deg']), deg(values['backoff_deg']),
                float(values['contact_torque_nm']), float(values['torque_abort_nm']),
                float(values['contact_confirm_sec']), deg(values['contact_velocity_deg_s']),
                deg(values['repeat_tolerance_deg']), deg(values['span_tolerance_deg']),
                deg(values['settle_tolerance_deg']))
        p.validate()
        return p

    def validate(self):
        numeric = list(self.__dict__.values())
        if not all(math.isfinite(v) for v in numeric):
            raise ValueError('Non-finite homing configuration')
        if self.reference_upper <= self.reference_lower or self.index not in range(7):
            raise ValueError('Invalid joint reference range')
        if any(v <= 0 for v in (self.speed, self.timeout, self.max_offset, self.lead,
                                self.backoff, self.contact_torque, self.torque_abort,
                                self.contact_time, self.contact_velocity,
                                self.repeat_tolerance, self.span_tolerance,
                                self.settle_tolerance)):
            raise ValueError('Homing limits must be positive')
        if self.contact_torque >= self.torque_abort or self.backoff <= self.lead:
            raise ValueError('Contact threshold/backoff incompatible with safety bounds')


def zero_from_stops(lower, upper, profile):
    if not all(math.isfinite(v) for v in (lower, upper)) or upper <= lower:
        raise HomingFault('Invalid or reversed mechanical stops')
    measured_span = upper - lower
    nominal_span = profile.reference_upper - profile.reference_lower
    if abs(measured_span - nominal_span) > profile.span_tolerance:
        raise HomingFault('Measured mechanical travel does not match configured reference')
    zero = .5 * ((lower - profile.reference_lower) + (upper - profile.reference_upper))
    if abs(zero) > profile.max_offset:
        raise HomingFault('Measured zero offset exceeds allowed range')
    return {'lower_rad': lower, 'upper_rad': upper, 'span_rad': measured_span,
            'encoder_zero_rad': zero, 'additive_model_offset_rad': -zero}


class GuardedHoming:
    """Rig.tick() maintains all joints; only the selected target changes."""
    def __init__(self, rig, *, period=.02, feedback_timeout=.2,
                 stationary_joint_tolerance=math.radians(2)):
        self.rig = rig
        self.period = period
        self.feedback_timeout = feedback_timeout
        self.stationary_joint_tolerance = stationary_joint_tolerance
        self.profile = None
        self.anchor = None
        self.history = []

    def sample(self):
        state = self.rig.tick(self.period)
        arrays = (state.position, state.velocity, state.torque, state.age)
        if any(len(a) != 7 for a in arrays) or not all(
                math.isfinite(v) for a in arrays for v in a):
            raise HomingFault('Invalid motor feedback')
        if any(v < 0 or v > self.feedback_timeout for v in state.age):
            raise HomingFault('Motor feedback stale')
        now = self.rig.now()
        self.history.append((now, state.position))
        while len(self.history) > 2 and self.history[1][0] < now - .12:
            self.history.pop(0)
        elapsed = now - self.history[0][0]
        if elapsed >= .08:
            velocity = tuple((q-old)/elapsed for q, old in zip(state.position, self.history[0][1]))
            state = Feedback(state.position, velocity, state.torque, state.age)
        if self.profile is not None:
            i = self.profile.index
            for j in range(7):
                if j != i and abs(state.position[j] - self.anchor[j]) > self.stationary_joint_tolerance:
                    raise HomingFault(f'Nonselected J{j+1} moved')
            if abs(state.torque[i]) > self.profile.torque_abort:
                raise HomingFault('Selected motor torque exceeded abort threshold')
            lower = self.profile.reference_lower - self.profile.max_offset - self.profile.backoff
            upper = self.profile.reference_upper + self.profile.max_offset + self.profile.backoff
            if not lower <= state.position[i] <= upper:
                raise HomingFault('Selected joint outside calibration envelope')
        return state

    def stationary_feedback(self):
        samples = []
        started = self.rig.now()
        while self.rig.now() - started < .4:
            samples.append(self.sample())
        if any(max(s.position[i] for s in samples)-min(s.position[i] for s in samples)
               > math.radians(.15) for i in range(7)):
            raise HomingFault('Arm position changed during stationary check')
        return samples[-1]

    def move(self, target):
        p = self.profile
        if hasattr(self.rig, 'set_motion_phase'):
            self.rig.set_motion_phase('move')
        state = self.sample()
        commanded = state.position[p.index]
        started = self.rig.now()
        stable_since = None
        last_trace = -math.inf
        while self.rig.now() - started < p.timeout:
            state = self.sample()
            error = target - state.position[p.index]
            # Retain bounded command bias to overcome static friction at the
            # requested physical position instead of settling short of it.
            step = max(-p.speed * self.period, min(p.speed * self.period, 2 * error * self.period))
            proposed = commanded + step
            proposed = max(state.position[p.index] - p.lead,
                           min(state.position[p.index] + p.lead, proposed))
            commanded = proposed
            self.rig.target(p.index, commanded)
            if self.rig.now() - last_trace >= .2:
                self.rig.event('move', joint=p.index + 1, target=target,
                               position=state.position[p.index], command=commanded,
                               velocity=state.velocity[p.index], torque=state.torque[p.index])
                last_trace = self.rig.now()
            if (abs(error) < p.settle_tolerance and
                    abs(state.velocity[p.index]) < p.contact_velocity):
                stable_since = self.rig.now() if stable_since is None else stable_since
                if self.rig.now() - stable_since >= p.contact_time:
                    return state.position[p.index]
            else:
                stable_since = None
        raise HomingFault('Move-to-zero/backoff timed out')

    def seek(self, direction):
        p = self.profile
        if hasattr(self.rig, 'set_motion_phase'):
            self.rig.set_motion_phase('seek')
        start = self.sample().position[p.index]
        commanded = start
        started = self.rig.now()
        contact_since = None
        contact_positions = []
        minimum_movement = min(p.backoff / 3, math.radians(.5))
        while self.rig.now() - started < p.timeout:
            state = self.sample()
            actual = state.position[p.index]
            limit = (p.reference_upper + p.max_offset if direction > 0
                     else p.reference_lower - p.max_offset)
            if (direction > 0 and actual > limit) or (direction < 0 and actual < limit):
                raise HomingFault('Search exhausted allowed travel')
            # Once contact is suspected, observe at constant command rather
            # than continuing to build stop force during confirmation.
            proposed = commanded if contact_since is not None else commanded + direction * p.speed * self.period
            commanded = (min(proposed, actual + p.lead) if direction > 0
                         else max(proposed, actual - p.lead))
            if not p.reference_lower - p.max_offset <= commanded <= p.reference_upper + p.max_offset:
                raise HomingFault('Search command exceeds calibration travel envelope')
            self.rig.target(p.index, commanded)
            self.rig.event('seek', joint=p.index + 1, direction=direction,
                           position=actual, command=commanded)
            moved = direction * (actual - start) >= minimum_movement
            residual_effort = self.rig.contact_effort(p.index, state)
            contact = (moved and abs(state.velocity[p.index]) < p.contact_velocity and
                       direction * (commanded - actual) > p.settle_tolerance and
                       direction * residual_effort >= p.contact_torque)
            if contact:
                contact_since = self.rig.now() if contact_since is None else contact_since
                contact_positions.append(actual)
                if max(contact_positions) - min(contact_positions) > p.repeat_tolerance:
                    contact_since = self.rig.now()
                    contact_positions = [actual]
                if self.rig.now() - contact_since >= p.contact_time:
                    self.rig.target(p.index, actual)
                    self.rig.event('stop_contact', joint=p.index + 1, position=actual)
                    return sum(contact_positions) / len(contact_positions)
            else:
                contact_since = None
                contact_positions = []
        raise HomingFault('Mechanical-reference search timed out')

    def measure_lower_reference(self, profile):
        """Measure J4's lower reference twice without permitting a zero write."""
        profile.validate()
        if profile.index != 3 or profile.reference_lower != 0:
            raise HomingFault('Lower-reference diagnostic is restricted to J4')
        initial = self.stationary_feedback()
        if abs(initial.position[3]) > math.radians(10):
            raise HomingFault('J4 must start within 10 degrees of the straight reference')
        self.profile = profile
        self.anchor = initial.position
        self.rig.hold(initial)
        self.rig.event('lower_reference_start', joint=4)
        try:
            self.move(initial.position[3] + profile.backoff)
            one = self.seek(-1)
            self.move(one + profile.backoff)
            two = self.seek(-1)
            if abs(two - one) > profile.repeat_tolerance:
                raise HomingFault('Repeated lower-reference contacts disagree')
            lower = .5 * (one + two)
            if abs(lower - profile.reference_lower) > profile.max_offset:
                raise HomingFault('Lower reference offset exceeds allowed range')
            self.move(lower + profile.backoff)
            result = {'joint': 'J4', 'measurement_only': True,
                      'lower_rad': lower, 'contact_positions_rad': [one, two],
                      'encoder_zero_candidate_rad': lower - profile.reference_lower,
                      'zero_pose_verified': False, 'motor_zero_written': False}
            self.rig.event('lower_reference_measured', **result)
            return result
        except BaseException:
            self.rig.hold_last()
            raise
        finally:
            self.profile = None

    def calibrate_lower_reference(self, profile):
        measurement = self.measure_lower_reference(profile)
        initial = self.stationary_feedback()
        self.profile = profile
        self.anchor = initial.position
        try:
            contact = self.seek(-1)
            if abs(contact - measurement['lower_rad']) > profile.repeat_tolerance:
                raise HomingFault('Final reference contact disagrees with measured reference')
            state = self.stationary_feedback()
            if abs(state.position[profile.index] - contact) > profile.settle_tolerance:
                raise HomingFault('Reference position changed before zero preparation')
            result = {**measurement, 'measurement_only': False,
                      'encoder_zero_rad': contact,
                      'additive_model_offset_rad': -contact,
                      'zero_pose_verified': True}
            self.rig.event('zero_pose_ready', **result)
            return result
        except BaseException:
            self.rig.hold_last()
            raise
        finally:
            self.profile = None

    def run(self, profile):
        profile.validate()
        initial = self.stationary_feedback()
        if any(abs(v) > profile.contact_velocity for v in initial.velocity):
            raise HomingFault('Arm is moving at homing start')
        self.profile = profile
        self.anchor = initial.position
        self.rig.hold(initial)
        self.rig.event('homing_start', joint=profile.index + 1)
        try:
            midpoint = .5 * (profile.reference_lower + profile.reference_upper)
            first = 1 if initial.position[profile.index] > midpoint else -1
            endpoints = {}
            for direction in (first, -first):
                if direction == first:
                    actual = self.sample().position[profile.index]
                    self.move(actual - direction * profile.backoff)
                one = self.seek(direction)
                self.move(one - direction * profile.backoff)
                two = self.seek(direction)
                if abs(two - one) > profile.repeat_tolerance:
                    raise HomingFault('Repeated stop contacts disagree')
                endpoints[direction] = .5 * (one + two)
                self.move(endpoints[direction] - direction * profile.backoff)
            result = zero_from_stops(endpoints[-1], endpoints[1], profile)
            self.move(result['encoder_zero_rad'])
            state = self.sample()
            if abs(state.position[profile.index] - result['encoder_zero_rad']) > profile.settle_tolerance:
                raise HomingFault('Computed zero was not reached')
            result['joint'] = f'J{profile.index+1}'
            result['zero_pose_verified'] = True
            result['motor_zero_written'] = False
            self.rig.event('zero_pose_ready', **result)
            return result
        except BaseException:
            self.rig.hold_last()
            raise
        finally:
            self.profile = None


def verify_zero_write(result, current, profile):
    if result.get('joint') != f'J{profile.index+1}' or not result.get('zero_pose_verified'):
        raise HomingFault('No verified zero pose for selected joint')
    if result.get('motor_zero_written'):
        raise HomingFault('Motor zero already written in this session')
    if any(len(a) != 7 for a in (current.position, current.velocity, current.torque, current.age)):
        raise HomingFault('Incomplete feedback before zero write')
    if any(v > .2 or v < 0 for v in current.age):
        raise HomingFault('Fresh feedback required before zero write')
    if not all(math.isfinite(v) for a in (current.position, current.velocity, current.torque, current.age) for v in a):
        raise HomingFault('Invalid feedback before zero write')
    if abs(current.position[profile.index] - result['encoder_zero_rad']) > profile.settle_tolerance:
        raise HomingFault('Joint moved away from computed zero')
    if any(abs(v) > profile.contact_velocity for v in current.velocity):
        raise HomingFault('Arm must be stationary for zero write')
