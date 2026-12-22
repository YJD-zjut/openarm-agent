"""Opt-in clarification of public contact-reference prerequisites, not permission."""
from rua_r05m.guard_feedback import GuardFeedback


def reference_state(sim, key):
    """Read existing caller-visible metadata; never call owner/verified/measure."""
    record = sim.targets.get(key) if isinstance(key, str) else None
    present = record is not None
    fresh = None
    center_present = None
    sid = None
    if present:
        args, sample = record
        sid = args.get('snapshot_id')
        center_present = sample.get('assumed_center_base_m') is not None
        try:
            sim.current(sid)
            fresh = True
        except ValueError:
            fresh = False
    return dict(
        contact_ref=key if isinstance(key, str) else None,
        reference_present=present, snapshot_id=sid, snapshot_fresh=fresh,
        center_hypothesis_present=center_present,
        source='Existing public selection metadata, read after refused call; not a new measurement.',
        association_verified=None, dispatch_authorization=None,
        physical_effect=None,
        limitation='The original close gate requires a center hypothesis and independent association checks. '
                   'A present hypothesis is not necessarily correct, sufficient, safe or authorized. '
                   'No object identity, center value or recovery action is supplied.')


class ContactFeedback(GuardFeedback):
    def call(self, sim, name, args, events):
        result = super().call(sim, name, args, events)
        if (name == 'execute_robot_action' and args.get('gripper_command') == 'close'
                and isinstance(result, dict) and result.get('dispatched') is False
                and result.get('error') in ('association_uncertain', 'missing_current_reference',
                                            'stale_snapshot', 'measurement_changed')):
            result = dict(result, contact_reference_state=reference_state(sim, args.get('contact_ref')))
        return result
