"""Offline task-performance metrics. Never certifies safety or authorizes I/O."""
from dataclasses import dataclass, fields

import numpy as np


@dataclass(frozen=True)
class TaskMotionCriteria:
    min_gain: float
    max_gain: float
    max_repeat_gain_range: float
    min_detectable_m: float
    onset_limit_s: float
    response_limit_s: float
    confirmation_dwell_s: float
    plateau_window_s: float
    plateau_span_m: float
    lateral_floor_m: float
    lateral_fraction: float
    max_feedback_gap_s: float
    hold_duration_s: float
    hold_radius_m: float
    hold_trend_m_per_s: float
    historical_precision_gate_m: float

    def __post_init__(self):
        values = [getattr(self,f.name) for f in fields(self)]
        if not np.isfinite(values).all() or min(values) <= 0:
            raise ValueError("Positive finite task criteria required")
        if self.min_gain >= self.max_gain or self.onset_limit_s > self.response_limit_s:
            raise ValueError("Inconsistent task criteria")


def _trace(times, xyz, criteria):
    t,p = np.asarray(times,float),np.asarray(xyz,float)
    if (t.ndim != 1 or p.shape != (len(t),3) or len(t)<2 or
            not np.isfinite(t).all() or not np.isfinite(p).all()):
        raise ValueError("Finite timestamped XYZ samples required")
    if np.any(np.diff(t)<=0) or np.any(np.diff(t)>criteria.max_feedback_gap_s):
        raise ValueError("Feedback discontinuity; do not join separated recordings")
    return t-t[0],p


def _first_sustained(t,condition,dwell):
    start = None
    for stamp,ok in zip(t,condition):
        if not ok: start=None
        elif start is None: start=float(stamp)
        if start is not None and stamp-start >= dwell: return start
    return None


def assess_response(times, actual_xyz_m, commanded_delta_m, criteria):
    """Time starts at command entry; observation includes the complete response.

    Final median is a reported performance statistic, not an online filter or
    a substitute for raw transient/safety checks. All samples constrain peak
    overshoot and cross-axis coupling. FK results remain model-only evidence.
    """
    t,p = _trace(times,actual_xyz_m,criteria)
    cmd = np.asarray(commanded_delta_m,float)
    if cmd.shape!=(3,) or not np.isfinite(cmd).all() or np.linalg.norm(cmd)==0:
        raise ValueError("Nonzero finite base-frame command required")
    size = float(np.linalg.norm(cmd)); axis=cmd/size
    delta=p-p[0]; projected=delta@axis
    lateral=np.linalg.norm(delta-projected[:,None]*axis,axis=1)
    tail=delta[t>=t[-1]-criteria.plateau_window_s]
    final=np.median(tail,axis=0)
    gain=float(final@axis/size)
    onset=_first_sustained(t,projected>=criteria.min_detectable_m,
                           criteria.confirmation_dwell_s)
    response=_first_sustained(t,projected>=max(criteria.min_gain*size,criteria.min_detectable_m),
                              criteria.confirmation_dwell_s)
    span=float(np.linalg.norm(np.ptp(tail,axis=0)))
    reasons=[]
    if t[-1]<criteria.response_limit_s+criteria.plateau_window_s:
        reasons.append("response_recording_incomplete")
    if not criteria.min_gain<=gain<=criteria.max_gain: reasons.append("response_gain")
    if onset is None or onset>criteria.onset_limit_s: reasons.append("response_onset")
    if response is None or response>criteria.response_limit_s: reasons.append("response_time")
    if float(np.max(projected))/size>criteria.max_gain: reasons.append("transient_overshoot")
    if float(np.min(projected)) < -criteria.min_detectable_m: reasons.append("reverse_transient")
    if float(np.max(lateral))>max(criteria.lateral_floor_m,criteria.lateral_fraction*size):
        reasons.append("cross_axis_coupling")
    if span>criteria.plateau_span_m: reasons.append("unstable_plateau")
    return dict(task_response_passed=not reasons,reasons=reasons,
        command_m=cmd.tolist(),actual_final_delta_m=final.tolist(),response_gain=gain,
        onset_s=onset,response_s=response,peak_lateral_m=float(np.max(lateral)),
        plateau_span_m=span,observation_duration_s=float(t[-1]),
        execution_authorized=False,safety_verified=False,physical_accuracy_verified=False)


def assess_hold(times, actual_xyz_m, criteria):
    """A task-level fixed-origin signal assessment, not a certified safety stop."""
    t,p = _trace(times,actual_xyz_m,criteria)
    delta=p-p[0]
    radius=float(np.linalg.norm(delta,axis=1).max())
    centered=t-t.mean()
    slope=(centered[:,None]*(p-p.mean(axis=0))).sum(axis=0)/(centered@centered)
    trend=float(np.linalg.norm(slope))
    reasons=[]
    if t[-1]<criteria.hold_duration_s: reasons.append("hold_recording_incomplete")
    if radius>criteria.hold_radius_m: reasons.append("task_hold_excursion")
    if trend>criteria.hold_trend_m_per_s: reasons.append("persistent_model_drift")
    return dict(task_hold_signal_passed=not reasons,reasons=reasons,
        fixed_origin_peak_m=radius,trend_m_per_s=trend,observation_duration_s=float(t[-1]),
        historical_precision_gate_passed=radius<=criteria.historical_precision_gate_m,
        execution_authorized=False,safety_verified=False,physical_accuracy_verified=False)


def assess_repeatability(trials,trial_ids,criteria):
    """Compare distinct runs of the SAME command at one pose/load condition.

    The caller must group by actual pose/load, not just requested amplitude.
    No calibration gain or online compensation is estimated/deployed here.
    """
    if len(trials)!=len(trial_ids) or len(set(trial_ids))!=len(trial_ids):
        raise ValueError("Distinct trial identifiers required; replays are not repetitions")
    if len(trials)<2:
        return dict(repeatability_passed=False,reasons=["insufficient_repetitions"],
                    execution_authorized=False,safety_verified=False)
    commands=np.array([r["command_m"] for r in trials],float)
    gains=np.array([r["response_gain"] for r in trials],float)
    if (commands.shape!=(len(trials),3) or not np.isfinite(commands).all()
            or not np.isfinite(gains).all() or np.max(abs(commands-commands[0]))>1e-12):
        raise ValueError("Group only identical finite signed commands")
    spread=float(np.ptp(gains))
    reasons=[]
    if not all(r["task_response_passed"] for r in trials): reasons.append("individual_response_failed")
    if spread>criteria.max_repeat_gain_range: reasons.append("unpredictable_response_gain")
    return dict(repeatability_passed=not reasons,reasons=reasons,
                gain_min=float(gains.min()),gain_max=float(gains.max()),gain_range=spread,
                trial_ids=list(trial_ids),execution_authorized=False,safety_verified=False)
