"""Finite representative ordering and deferred search; no geometry or controls."""
import math
from collections import defaultdict


def family(candidate):
    return (candidate.get('pose_estimate_kind','raw'),candidate.get('strategy'),
            candidate.get('approach_tilt_deg'),candidate.get('tool_roll_deg'))


def ordered_indices(candidates):
    groups=defaultdict(list)
    for i,c in enumerate(candidates):groups[family(c)].append(i)
    # Original model preference is the tiebreaker; do not optimize against old IDs.
    for indices in groups.values():indices.sort(key=lambda i:(candidates[i].get('rotation_change_rad',math.inf),i))
    for indices in groups.values():
        if len(indices)>2:
            first=indices[0];base=candidates[first].get('rotation_base_tcp')
            if base:
                distance=lambda i:sum((a-b)**2 for ra,rb in zip(base,candidates[i]['rotation_base_tcp']) for a,b in zip(ra,rb))
                second=max(indices[1:],key=distance);indices.remove(second);indices.insert(1,second)
    result=[]
    while any(groups.values()):
        for group in groups.values():
            if group:result.append(group.pop(0))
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
