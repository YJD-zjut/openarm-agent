"""Optional geometry evidence from the actual local preview call. No new search."""
from collections import Counter
from math import isfinite
import re

from rua_r05m.simple_framework import SimpleBody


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


class PreviewEvidence:
    def preview(self,snapshot_id,view,index,destination=None,fit_wrist=False):
        offset=len(self.candidates)
        before=(self.snap,len(self.ops),self.d.time)
        try:
            result=super().preview(snapshot_id,view,index,destination,fit_wrist)
        except ValueError as error:
            if str(error)!='candidate_search_exhausted':
                raise
            # Older shared ViewBody raises instead of carrying a scoped result.
            result=dict(error=str(error),executed=False,options=[])
        if (result.get('error')!='candidate_search_exhausted' or result.get('executed') is not False
                or result.get('options')!=[] or self.snap!=snapshot_id
                or before!=(self.snap,len(self.ops),self.d.time)):
            return result
        self.current(snapshot_id)
        rows=self.candidates[offset:]
        evidence=summarize(rows,snapshot_id)
        if not evidence or result.get('checked',evidence['checked'])!=evidence['checked']:
            return result
        scope=dict(snapshot_id=snapshot_id,input_camera=view,input_surface_index=index,attempts=len(rows))
        if 'search_evidence' in result and any(result['search_evidence'].get(k)!=v for k,v in scope.items()):
            return result
        out=dict(result,checked=evidence['checked'])
        if 'search_evidence' not in out:
            out['search_evidence']=dict(**scope,scope='Local preview only. Global reach and cutoff unknown.')
        if evidence['first_predicted_pairs']:
            out['predicted_interference']=dict(
                **scope,operation_number=len(self.ops),sim_s=float(self.d.time),
                first_predicted_pairs=evidence['first_predicted_pairs'],
                scope='First reported geometry pair per rejected collision attempt in this local preview. '
                      'Predicted, not observed contact. Attempts can share a solution. '
                      'No conclusion on alternative paths, other actions, or global feasibility.')
        return out


class ExplainedBody(PreviewEvidence,SimpleBody):
    """Explicitly selected only. All controller, payload and safety handling inherited."""
