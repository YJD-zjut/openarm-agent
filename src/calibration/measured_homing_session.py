"""Measurement-only sequence integration; transport and feedback are injected.

This module never enables, disables, or writes zero to a motor.
"""
import math


class MeasuredHomingSession:
    def __init__(self, sequence_module, feedback, support, profiles, checkpoint, command_fields):
        self.module = sequence_module
        self.feedback = feedback
        self.support = support
        self.profiles = profiles
        self.checkpoint = checkpoint
        self.command_fields = command_fields
        self.failed = False
        self.completed = False
        for identity in range(8):
            profile = profiles[identity]
            for key in ('max_travel_rad', 'torque_abort', 'timeout_sec'):
                if not math.isfinite(profile[key]) or profile[key] <= 0:
                    raise ValueError('Missing or invalid per-joint bounds')

    def _fresh(self, identity):
        self.feedback.require_all(enabled=True)
        return True

    def run_right(self, openarm, arm, gripper):
        if self.failed or self.completed:
            raise RuntimeError('Session cannot automatically restart')
        module = self.module
        session = self
        class Component:
            def __init__(self, component, gripper=False):
                self.component, self.gripper = component, gripper
            def get_motors(self):
                return self.component.get_motors()
            def mit_control_one(self, index, parameter):
                identity = 7 if self.gripper else index
                session.support.transmit(identity, session.command_fields(parameter))
        arm, gripper = Component(arm), Component(gripper, True)
        old_move, old_search = module.interpolate, module.bump_to_limit
        def guards(identity, search):
            identity = int(identity)
            self.feedback.require_all(enabled=True)
            self.checkpoint(identity, 'search' if search else 'move')
            profile = self.profiles[identity]
            result = dict(feedback_fresh=self._fresh,
                          abort_hold=self.support.hold_once,
                          max_travel_rad=profile['max_travel_rad'])
            if search:
                result.update(timeout_sec=profile['timeout_sec'],
                              torque_abort=profile['torque_abort'])
            return result
        def move(robot, component, identity, delta, **kwargs):
            return old_move(robot, component, identity, delta,
                            **kwargs, **guards(identity, False))
        def search(robot, component, identity, **kwargs):
            return old_search(robot, component, identity,
                              **kwargs, **guards(identity, True))
        try:
            self.feedback.require_all(enabled=True)
            module.interpolate, module.bump_to_limit = move, search
            result = module._run_right_sequence(openarm, arm, gripper, module.MECH_LIM_V1)
            self.feedback.require_all(enabled=True)
            self.support.hold_once()
            self.completed = True
            return {'measurement': result, 'zero_written': False,
                    'physical_stop_verified': False}
        except BaseException:
            self.failed = True
            self.support.hold_once()
            raise
        finally:
            module.interpolate, module.bump_to_limit = old_move, old_search
