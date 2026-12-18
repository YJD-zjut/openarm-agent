"""Measured body/observation relation, without task stages or dispatch authority."""
import copy
import numpy as np

class SelfWorld:
    def __init__(self):self._bodies={};self._observations={}
    def record_body(self,state):
        s=copy.deepcopy(state)
        if not all(isinstance(s.get(k),str) and s[k] for k in ('state_id','body_id','frame')):raise ValueError('body_identity')
        if not np.isfinite(s.get('time_s',float('nan'))):raise ValueError('body_time')
        for k,n in [('tcp_m',3),('quat_xyzw',4),('velocity_m_s',3)]:
            if s.get(k) is not None and (np.shape(s[k])!=(n,) or not np.isfinite(s[k]).all()):raise ValueError(k)
        if s.get('quat_xyzw') is not None and not np.isclose(np.linalg.norm(s['quat_xyzw']),1):raise ValueError('quaternion')
        sid=s['state_id']
        if sid in self._bodies and self._bodies[sid]!=s:raise ValueError('conflicting_state_identity')
        self._bodies[sid]=s
    def attach(self,observation):
        i=observation.identity
        if i.state_id not in self._bodies:raise ValueError('unpaired_observation')
        s=self._bodies[i.state_id]
        if s['time_s']!=i.time_s or s['frame']!=i.frame:raise ValueError('observation_pairing')
        key=(i.snapshot_id,i.camera)
        if key in self._observations and self._observations[key] is not observation:raise ValueError('conflicting_observation_identity')
        self._observations[key]=observation
    def body(self,state_id):return dict(measurement=copy.deepcopy(self._bodies[state_id]),prediction=None,unknown=['holding object unless independently evidenced','future motion'])
    def surface_relation(self,snapshot_id,camera,pixel):
        o=self._observations[(snapshot_id,camera)];s=self._bodies[o.identity.state_id]
        if len(pixel)!=2 or any(type(v) is not int for v in pixel):raise ValueError('pixel')
        x,y=pixel;h,w=o.view.depth.shape
        if not 0<=x<w or not 0<=y<h or not o.view.valid[y,x]:raise ValueError('invalid_depth_or_pixel')
        if s.get('tcp_m') is None:raise ValueError('tcp_unknown')
        p=o.view.xyz[y,x];delta=p-np.array(s['tcp_m'])
        return dict(source=o.provenance(),surface_m=p.tolist(),tcp_to_visible_surface_world_m=delta.tolist(),distance_m=float(np.linalg.norm(delta)),prediction=None,uncertainty='visible sample; not object identity, grasp point or collision clearance')

    def project_translation(self,state_id,frame,translation_m):
        """Coordinate expression only. No IK, contact, dispatch or target selection."""
        from scipy.spatial.transform import Rotation
        state=self._bodies[state_id]
        v=np.asarray(translation_m)
        if v.shape!=(3,) or v.dtype.kind not in 'iuf' or not np.isfinite(v).all():
            raise ValueError('translation_m')
        if frame=='tcp':
            if state.get('quat_xyzw') is None:
                raise ValueError('orientation_unknown')
            v=Rotation.from_quat(state['quat_xyzw']).apply(v)
        elif frame!=state['frame']:
            raise ValueError('frame_mismatch')
        return dict(state_id=state_id,time_s=state['time_s'],frame=state['frame'],
                    conditional_translation_m=v.tolist(),executed=False,feasible=None,
                    actual_effect=None,assumes='rigid frame at referenced snapshot')
