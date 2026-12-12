"""Finite representative ordering and deferred search; no geometry or controls."""
import math
from collections import defaultdict


def family(candidate):
    return (candidate.get('pose_estimate_kind','raw'),
            candidate.get('face_alignment',{}).get('selected_face_pair_axis','unknown'),candidate.get('strategy'),
            candidate.get('approach_tilt_deg'),candidate.get('tool_roll_deg'))


def ordered_indices(candidates, preferred_indices=()):
    """Level 1 covers every allowed face before Level 2 exhausts peers."""
    groups=defaultdict(list)
    for i,c in enumerate(candidates):
        face=c.get('face_alignment',{}).get('selected_face_pair_axis','unknown')
        groups[(c.get('pose_estimate_kind','raw'),face,c.get('strategy'))].append(i)
    preference={index:rank for rank,index in enumerate(preferred_indices)}
    for group in groups.values():
        group.sort(key=lambda i:(preference.get(i,math.inf),candidates[i].get('rotation_change_rad',math.inf),i))
    # Round-robin the face/geometry groups rather than exhaust the first group.
    queues=[list(group) for group in groups.values()]
    result=[]
    while any(queues):
        for queue in queues:
            if queue:result.append(queue.pop(0))
    return result


def failure_signature(result):
    error=result.get('error');stage=result.get('failed_stage')
    if error=='compensated_goal_not_reachable':return (error,stage)
    if error=='path_collision':
        pairs=tuple(sorted(tuple(sorted(p)) for p in result.get('evidence',{}).get('contacts',[])))
        if pairs:return (error,stage,pairs)
    return None


def defer_family(candidate,history):
    """Two distinct directions in this family with the same concrete failure.

    Deferred is not rejected/exhausted: exhaustive mode remains available. Other
    strategy/tilt/roll/geometry families are still checked in this call.
    """
    rows=[r for r in history if family(r['candidate'])==family(candidate)]
    directions={(r['candidate'].get('approach_azimuth_deg'),r['candidate'].get('yaw_variant_deg')) for r in rows}
    signatures=[failure_signature(r['result']) for r in rows]
    return len(directions)>=2 and bool(signatures) and signatures[0] is not None and all(s==signatures[0] for s in signatures)


def duplicate_of(candidate, evaluated):
    """Only identical full key poses are redundant; no proximity cutoff."""
    poses=candidate.get('key_tcp_poses')
    if not poses:return None
    for index,other in evaluated:
        if (other.get('key_tcp_poses')==poses
            and other.get('_search_surface')==candidate.get('_search_surface')):return index
    return None


def search_levels(candidates, preferred_indices=()):
    ordered=ordered_indices(candidates, preferred_indices)
    seen=set();first=[];second=[]
    for i in ordered:
        c=candidates[i]
        axis=tuple(round(float(v),6) for v in c.get('face_alignment',{}).get('closing_axis_base',[]))
        key=(c.get('pose_estimate_kind','raw'),c.get('face_alignment',{}).get('selected_face_pair_axis'),
             c.get('strategy'),axis,c.get('approach_azimuth_deg'),c.get('yaw_variant_deg'))
        if key in seen:second.append(i)
        else:first.append(i);seen.add(key)
    # Ordered Agent choices may cross geometry/face families. Diversify
    # remaining peers only after these explicit preferences.
    priority = list(dict.fromkeys(i for i in preferred_indices if i in ordered))
    return (priority + [i for i in first if i not in priority],
            [i for i in second if i not in priority])


def candidate_states(order, rows, duplicates, deferred):
    states={str(i):'deferred' if i in deferred else 'unsearched' for i in order}
    for duplicate in duplicates:states[str(duplicate['index'])]='duplicate_skipped'
    for row in rows:
        result=row['result']
        state='search_failed'
        if result.get('status')=='succeeded':state='prepared'
        elif result.get('planning_request_unconfirmed'):state='planning_unconfirmed'
        elif result.get('error')=='search_budget_exhausted':state='budget_exhausted'
        states[str(row['candidate_index'])]=state
    return states
