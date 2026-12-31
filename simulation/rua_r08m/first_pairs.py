"""R06 monitor 2d1dd0fd projected_pairs.py role/summary, scoped R08 reuse."""
from collections import Counter
from math import isfinite
import re



def role(name):
    if not isinstance(name,str):
        return 'unknown'
    if name in ('bracket','d435_case'):
        return {'bracket':'wrist_camera_bracket','d435_case':'wrist_camera'}[name]
    if name=='front_table':
        return 'table'
    if re.fullmatch(r'block[0-9]+',name):
        return 'scene_geometry'
    arm=re.fullmatch(r'openarm_(left|right)_((?:left|right)_finger|link[0-9]+|hand)_collision',name)
    if arm:
        return arm[1] + ('_finger' if arm[2].endswith('finger') else '_arm')
    return 'unknown'


def summarize(rows, sid):
    """One first predicted overlap per rejected seed; no raw IDs or geometry oracle."""
    if not rows or not isinstance(sid,str) or not sid:
        return None
    grouped=Counter()
    reasons=Counter()
    for r in rows:
        if not isinstance(r,dict) or r.get('snapshot_id')!=sid:
            return None
        stage, why=r.get('stage'),r.get('rejected')
        if stage in ('contact_ik','approach_ik','inspection_ik'):
            if why!='ik':
                return None
        elif stage=='collision':
            if (not isinstance(why,(tuple,list)) or not why or not isinstance(why[0],(tuple,list))
                    or len(why[0])!=3):
                return None
            a,b,gap=why[0]
            if type(gap) not in (int,float) or not isfinite(gap):
                return None
            pair=tuple(sorted((role(a),role(b))))
            grouped[pair]+=1
        else:
            return None
        reasons[stage]+=1
    return dict(checked=dict(reasons),
                first_predicted_pairs=[dict(parts=list(pair),attempts=count)
                    for pair,count in sorted(grouped.items())])
