"""A history of measurements, not object ownership or action authority."""
import math


def relation(previous, event, body):
    e=event
    if (body['state_id']!=e['state_id'] or body['time_s']!=e['time_s']
            or body['finger_contacts']!=e['contacts'] or body['quat_xyzw']!=e['quat_xyzw']
            or not math.isfinite(e['time_s'])):
        raise ValueError('body_event_mismatch')
    def touch(r):
        flags=r.get('contacts') or {}
        if any(type(flags.get(k)) is not bool for k in ('left','right')):
            return None
        return flags['left'] and flags['right']
    result=dict(cue_parts=len(e['boxes_xywh']),bilateral=touch(e),load=None,support=None,
                cue_owner=None,operation_count=body['operation_count'])
    if previous is None:
        return result
    p=previous
    if (e['prior']!=p['revision'] or e['captured_ns']<=p['captured_ns'] or
            e['time_s']<p['time_s'] or any(p[k]!=e[k] for k in
            ('run','reference','camera','body_id','frame','seed'))):
        raise ValueError('discontinuous_history')
    a,b=touch(p),touch(e)
    if a is not None and b is not None and a!=b:
        result['bilateral_transition']='gained' if b else 'lost'
    if p.get('invalidated_by') is not None:
        result['boundary']='prior_invalidated'
    elif e['time_s']>p['time_s']:
        errors={k:e[k+'_error_m'] for k in ('stationary','translating','tcp_rigid')
                if e.get(k+'_error_m') is not None}
        if errors:
            result['conditional_visible_error_m']=errors
    return result
