"""F-I00 optional semantics. No controller imports, no dispatch or safety inference."""
import math


def feedback(*, sample_id, time_s, contacts, opening_m, tcp_m):
    """Publish only measured body channels. Never infer load from geometry."""
    if not isinstance(sample_id, str) or not sample_id or len(tcp_m) != 3:
        raise ValueError("identity/pose")
    if not all(math.isfinite(x) for x in (*tcp_m, opening_m, time_s)) or opening_m < 0:
        raise ValueError("invalid measurement")
    if set(contacts) != {'left','right'} or any(type(v) not in (bool,type(None)) for v in contacts.values()):
        raise ValueError("contact flags")
    return dict(sample_id=sample_id, time_s=time_s, contacts=dict(contacts),
                opening_m=opening_m, tcp_m=list(tcp_m), load_transfer=None,
                source="simulated finger flags and body kinematics; no load sensor")


def assessment(*, trial, actual, strict, actor, stop, intent=None, hardware_spec=None):
    """Offline. None means unobserved, never approval. No scalar reward."""
    if not trial or actor not in ('developer','selected','free','mixed','unknown'):
        raise ValueError('identity/decision source')
    if any(type(x) not in (bool,type(None)) for x in (intent,strict,hardware_spec)):
        raise ValueError('invalid outcome')
    return dict(trial=trial, physical=dict(actual), registered=strict,
                intent=intent, hard_spec=hardware_spec, agency=actor,
                termination=stop, safety=None, training_label=None)
