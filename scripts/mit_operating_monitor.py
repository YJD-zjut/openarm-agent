"""Proposed runtime monitor adapter; no robot or ROS I/O on import.

Policy changes require approval with a newly hashed motion plan. Diagnostic
boundary status alone grants no motion permission. Stop means publication halt,
not verified physical braking.
"""
from dataclasses import asdict,dataclass
import math
from mit_position_window_review import JointWindowReview,interval_review


@dataclass(frozen=True)
class OperatingPolicy:
    reported_speed_stop_rad_s: float=.25
    window_review_rad_s: float=.12
    # Operator approved 2026-12-08: only the position-window stop upper
    # bound changes; diagnostic review, sample window and raw-speed gates stay.
    window_stop_upper_rad_s: float=.20
    window_sec: float=.10
    endpoint_tolerance_sec: float=.02
    maximum_window_gap_sec: float=.025

    def __post_init__(self):
        if not all(math.isfinite(x) for x in asdict(self).values()):
            raise ValueError('Nonfinite operating policy')
        if not 0<self.window_review_rad_s<self.window_stop_upper_rad_s<self.reported_speed_stop_rad_s:
            raise ValueError('Inconsistent pre-reviewed operating limits')

    def to_dict(self): return asdict(self)


class OperatingMonitor:
    def __init__(self,policy=None):
        self.policy=policy or OperatingPolicy()
        self.windows=JointWindowReview(limit=self.policy.window_review_rad_s,
            window=self.policy.window_sec,tolerance=self.policy.endpoint_tolerance_sec,
            max_gap=self.policy.maximum_window_gap_sec)
        self.phase_started={}

    def observe(self,joint,t,q,v,state,phase,row_index):
        if not math.isfinite(v): raise ValueError('Nonfinite reported velocity')
        event=self.windows.observe(joint,t,q,phase,row_index,v)
        key=(joint,phase)
        self.phase_started.setdefault(key,t)
        event['runtime_action']='evaluate only; caller must record event before acting'
        event['policy']=self.policy.to_dict()
        if state!=1:
            return dict(event,decision='halt',reason='Motor state is not enabled')
        if abs(v)>self.policy.reported_speed_stop_rad_s:
            return dict(event,decision='halt',reason='Reported velocity exceeds operating stop limit')
        if event['classification']=='unavailable':
            warmup=('warmup' in event.get('reason','').lower() and
                    t-self.phase_started[key]<=self.policy.window_sec+self.policy.endpoint_tolerance_sec)
            return dict(event,decision='warmup' if warmup else 'halt',reason=event['reason'])
        envelope=interval_review(event['dq_rad'],event['dt_sec'],event['position_code_step_rad'],
                                 self.policy.window_stop_upper_rad_s)
        event['operating_stop_interval']=envelope
        # Even overlap with the operating stop boundary halts for review.
        if envelope['interval_upper_rad_s']>=self.policy.window_stop_upper_rad_s:
            return dict(event,decision='halt',reason='Position-window upper band reaches operating stop limit')
        if event['classification'] in ('boundary_uncertain','above_quantization_band'):
            return dict(event,decision='record_review',reason='Diagnostic window condition; approved operating gates still apply')
        return dict(event,decision='within_operating_policy',reason='No current operating gate triggered')
