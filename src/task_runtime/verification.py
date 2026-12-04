"""Ground a single Agent verification verdict in its current evidence revision.

No force, clearance or numerical success thresholds are invented here. The
Agent supplies the assessment at the VERIFY skill boundary, avoiding a second
hidden model call. Missing/unconfirmed evidence returns uncertainty.
"""
from copy import deepcopy
import numpy as np
from scipy.spatial.transform import Rotation


def object_matrix(obj):
    p=obj['pose'];t=np.eye(4)
    t[:3,3]=[p['position'][k] for k in 'xyz']
    t[:3,:3]=Rotation.from_quat([p['orientation'][k] for k in 'xyzw']).as_matrix()
    return t.tolist()


class SessionVisionVerifier:
    def __init__(self, scenes, *, tcp_link, touch_links, object_locator=None):
        self.scenes,self.tcp_link,self.touch_links=scenes,tcp_link,list(touch_links)
        self.object_locator=object_locator

    def _assessment(self,state,params):
        a=deepcopy(params.get('assessment',{}));obs=state.get('observation') or {}
        if (a.get('revision')!=obs.get('revision') or not obs.get('available')
                or not a.get('evidence_used')):
            return {'verdict':'uncertain','reason':'verification_evidence_missing_or_unbound'}
        # A gripper-open/closed command is never a verification assessment.
        if a.get('verdict') not in ('confirmed','failed','uncertain'):
            return {'verdict':'uncertain','reason':'verification_verdict_missing'}
        return a

    def grasp(self,state,params):
        a=self._assessment(state,params)
        if a['verdict']!='confirmed':return {'status':'uncertain','verdict':a['verdict'],'evidence':a}
        oid=state['goal']['object_id'];record=self.scenes.records[oid]
        t=state['robot'].get('T_base_tcp')
        if t is None or not a.get('object_between_fingers'):
            return {'status':'uncertain','verdict':'uncertain','evidence':a}
        return {'status':'succeeded','verdict':'confirmed','evidence':{
            **a,'base_tcp':t,'base_object':object_matrix(record['object']),
            'world_revision':record['revision'],'tcp_link':self.tcp_link,
            'touch_links':self.touch_links,
            'object_pose_source':'retained world geometry judged applicable by current Agent assessment'}}

    def place(self,state,params):
        a=self._assessment(state,params)
        needed=('object_left_gripper','object_in_target_region','object_supported')
        if a['verdict']!='confirmed' or any(a.get(k) is not True for k in needed):
            return {'status':'uncertain','verdict':a.get('verdict','uncertain'),'evidence':a}
        # World pose must come from current measured geometry, not desired place pose.
        observed=(state['observation'].get('observed_objects') or {}).get(state['goal']['object_id'])
        if observed is None and self.object_locator is not None:
            observed=self.object_locator(state,a)
        if observed is None:
            return {'status':'uncertain','verdict':'uncertain',
                    'evidence':{**a,'reason':'fresh_observed_object_pose_unavailable'}}
        return {'status':'succeeded','verdict':'confirmed','evidence':{**a,'observed_object':observed}}
