"""Offline stage-A acceptance of saved, read-only feedback; never commands ROS."""
import numpy as np

from .probe_contract import joints


def review(samples, forward, *, topic_publishers, action_clients):
    reasons = []
    if len(samples) < 2:
        return {"eligible":False,"execution_authorized":False,"reasons":["insufficient feedback"]}
    q = np.array([joints(s["actual_rad"]) for s in samples])
    ref = np.array([joints(s["reference_rad"]) for s in samples])
    stamps = np.array([s["ros_timestamp"] for s in samples],float)
    host = np.array([s["host_monotonic"] for s in samples],float)
    if (not np.isfinite(stamps).all() or not np.isfinite(host).all() or
        np.any(np.diff(stamps) <= 0) or np.any(np.diff(stamps) > .25) or
        np.any(np.diff(host) <= 0) or np.any(np.diff(host) > .25)):
        reasons.append("feedback timestamp discontinuity")
    if stamps[-1]-stamps[0] < 10:
        reasons.append("less than 10 seconds observed")
    for s in samples:
        ages = [s.get(k) for k in ("actual_age_sec","reference_age_sec",
                                   "dynamic_age_sec","dynamic_source_age_sec")]
        if any(v is None or not np.isfinite(v) or v < 0 or v > .25 for v in ages):
            reasons.append("missing or stale feedback/compensation metadata")
            break
    # FK is deterministic for this fixed model. Reuse exact encoder states,
    # preserving every sample/instantaneous extremum without blocking the ROS
    # callback thread on hundreds of duplicate kinematics evaluations.
    unique_q, inverse = np.unique(q,axis=0,return_inverse=True)
    unique_xyz = np.array([forward(values)[:3,3] for values in unique_q])
    xyz = unique_xyz[inverse]
    if not np.isfinite(xyz).all():
        reasons.append("nonfinite FK")
    qspan = float(np.ptp(q,axis=0).max())
    pspan = float(np.linalg.norm(np.ptp(xyz,axis=0)))
    gap = float(abs(ref-q).max())
    if qspan > .0008: reasons.append("joint drift exceeds stage-A quietness bound")
    if pspan > .00035: reasons.append("model TCP drift exceeds stage-A quietness bound")
    if np.max(abs(ref-ref[0])) > 1e-6: reasons.append("reference changed during observation")
    if gap > .001: reasons.append("reference/actual gap requires supported review")
    if topic_publishers != 0: reasons.append("trajectory topic publisher present or count unknown")
    if action_clients: reasons.append("other action clients require isolation/review")
    return {"eligible":not reasons,"execution_authorized":False,"reasons":reasons,
            "max_joint_span_rad":qspan,"model_tcp_span_norm_m":pspan,
            "max_reference_actual_gap_rad":gap,"other_action_clients":list(action_clients),
            "note":"Graph observations cannot prove exclusive ownership; physical support and approval still required"}
