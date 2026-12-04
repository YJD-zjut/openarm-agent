"""Explicit retained-command support, independent of robot transport.

Holding a reference is not proof of motion arrest. Transport failures propagate.
"""
import math


class RetainedHomingSupport:
    def __init__(self, send_arm, send_gripper, arm_commands, gripper_command):
        self.send_arm = send_arm
        self.send_gripper = send_gripper
        self.arm_commands = tuple(self._command(row) for row in arm_commands)
        if len(self.arm_commands) != 7:
            raise ValueError('Seven complete MIT commands required')
        self.gripper_command = self._command(gripper_command)
        self.frozen = False
        self.transport_fault = False

    @staticmethod
    def _command(values):
        values = tuple(values)
        if len(values) != 5 or not all(math.isfinite(v) for v in values):
            raise ValueError('Expected finite kp,kd,position,velocity,feedforward')
        if values[0] < 0 or values[1] < 0:
            raise ValueError('Negative MIT gain')
        return values

    def transmit(self, identity, command):
        if self.frozen:
            raise RuntimeError('Motion frozen; explicit recovery required')
        if not isinstance(identity, int) or not 0 <= identity <= 7:
            raise ValueError('Invalid joint identity')
        command = self._command(command)
        if identity == 7:
            self.gripper_command = command
        else:
            updated = list(self.arm_commands)
            updated[identity] = command
            self.arm_commands = tuple(updated)
        # Store the complete intended vector before I/O: on partial delivery,
        # retain it rather than inventing a feedback-based reference reset.
        self._send()

    def _send(self):
        try:
            self.send_arm(self.arm_commands)
            self.send_gripper(self.gripper_command)
        except BaseException:
            self.frozen = True
            self.transport_fault = True
            raise

    def hold_once(self):
        self.frozen = True
        self._send()
        return {'command_transmitted': True, 'physical_stop_verified': False,
                'transport_fault_previously_seen': self.transport_fault}

    def refresh(self):
        """Resend the exact cached vector, including while frozen."""
        self._send()
