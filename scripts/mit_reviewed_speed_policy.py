"""Offline proposal only. No CAN/ROS I/O; requires approval before deployment."""
from mit_operating_monitor import OperatingMonitor, OperatingPolicy


class ReviewedSpeedMonitor:
    immediate_limit = .35
    sustained_limit = .25
    sustained_sec = .03

    def __init__(self):
        self.base = OperatingMonitor(OperatingPolicy(reported_speed_stop_rad_s=self.immediate_limit))
        self.streaks = {}

    def observe(self, joint, t, q, v, state, phase, row_index):
        event = self.base.observe(joint, t, q, v, state, phase, row_index)
        previous = self.streaks.get(joint)
        if abs(v) > self.sustained_limit:
            start = (previous[0] if previous and previous[2] == phase and
                     t-previous[1] <= .025 else t)
            self.streaks[joint] = (start, t, phase)
            duration = t-start
        else:
            self.streaks.pop(joint, None)
            duration = 0.
        event['speed_policy_proposal'] = dict(immediate_rad_s=.35,
            sustained_rad_s=.25, sustained_duration_sec=.03,
            consecutive_received_samples_only=True, observed_sustained_sec=duration)
        if event['decision'] == 'halt':
            return event
        if duration >= self.sustained_sec-1e-12:
            return dict(event, decision='halt', reason='Reported speed exceeds 0.25 for 30 ms of consecutive feedback')
        if abs(v) > self.sustained_limit:
            return dict(event, decision='record_review', reason='Short reported-speed excursion; independent operating gates remain active')
        return event
