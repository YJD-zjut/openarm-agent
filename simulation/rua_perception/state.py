"""Measured body/observation relation, without task stages or dispatch authority."""
import copy
import numpy as np
from dataclasses import dataclass


@dataclass(frozen=True)
class ObjectMeasurement:
    """A measured visible object state, never a task truth label."""

    object_id: str
    snapshot_id: str
    state_id: str
    time_s: float
    frame: str
    position_m: tuple
    visible_extent_m: tuple | None
    visible: bool
    confidence: float | None
    source: str
    revision: int = 0

    def __post_init__(self):
        if not all(isinstance(v, str) and v for v in
                   (self.object_id, self.snapshot_id, self.state_id, self.frame, self.source)):
            raise ValueError('object_identity')
        if not np.isfinite(self.time_s):
            raise ValueError('object_time')
        p = tuple(float(v) for v in self.position_m)
        if len(p) != 3 or not np.isfinite(p).all():
            raise ValueError('object_position')
        object.__setattr__(self, 'position_m', p)
        if self.visible_extent_m is not None:
            e = tuple(float(v) for v in self.visible_extent_m)
            if len(e) != 3 or any(v < 0 for v in e) or not np.isfinite(e).all():
                raise ValueError('visible_extent_m')
            object.__setattr__(self, 'visible_extent_m', e)
        if self.confidence is not None and (not np.isfinite(self.confidence) or not 0 <= self.confidence <= 1):
            raise ValueError('confidence')
        if type(self.visible) is not bool:
            raise ValueError('visible')
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError('revision')

    def as_measurement(self):
        return dict(object_id=self.object_id, snapshot_id=self.snapshot_id,
                    state_id=self.state_id, time_s=self.time_s, frame=self.frame,
                    position_m=list(self.position_m),
                    visible_extent_m=None if self.visible_extent_m is None else list(self.visible_extent_m),
                    visible=self.visible, confidence=self.confidence, source=self.source,
                    revision=self.revision)

class SelfWorld:
    def __init__(self):self._bodies={};self._observations={};self._objects={};self._snapshot_states={}

    def _bind(self, snapshot, state):
        if self._snapshot_states.setdefault(snapshot, state) != state:
            raise ValueError('conflicting_snapshot_state')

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
        self._bind(i.snapshot_id, i.state_id)
        key=(i.snapshot_id,i.camera)
        if key in self._observations and self._observations[key] is not observation:raise ValueError('conflicting_observation_identity')
        self._observations[key]=observation

    def record_object(self, measurement):
        if not isinstance(measurement, ObjectMeasurement):
            raise ValueError('object_measurement')
        if measurement.state_id not in self._bodies:
            raise ValueError('unpaired_object')
        body = self._bodies[measurement.state_id]
        if body['time_s'] != measurement.time_s or body['frame'] != measurement.frame:
            raise ValueError('object_pairing')
        self._bind(measurement.snapshot_id, measurement.state_id)
        key = (measurement.object_id, measurement.snapshot_id, measurement.revision)
        value = measurement.as_measurement()
        if key in self._objects and self._objects[key] != value:
            raise ValueError('conflicting_object_identity')
        self._objects[key] = value

    def object(self, object_id, snapshot_id, revision=None):
        if revision is None:
            candidates = [key for key in self._objects if key[:2] == (object_id, snapshot_id)]
            if not candidates:
                raise ValueError('unknown_object_snapshot')
            revision = max(key[2] for key in candidates)
        try:
            value = copy.deepcopy(self._objects[(object_id, snapshot_id, revision)])
        except KeyError as error:
            raise ValueError('unknown_object_snapshot') from error
        value['unknown'] = ['full_shape', 'occluded_surface', 'holding_status']
        return value

    def record_region(self, object_id, snapshot_id, camera, mask, revision=0):
        """Caller supplies the association. Only estimate the visible subset."""
        obs = self._observations[snapshot_id, camera]
        i = obs.identity
        mask = np.asarray(mask)
        if mask.dtype.kind != 'b' or mask.shape != obs.view.valid.shape:
            raise ValueError('region_mask')
        points = obs.view.xyz[mask & obs.view.valid]
        if not len(points):
            raise ValueError('no_valid_depth')
        self.record_object(ObjectMeasurement(
            object_id, snapshot_id, i.state_id, i.time_s, i.frame,
            np.median(points, axis=0), np.ptp(points, axis=0), True, None,
            f'{i.source}/{camera}/visible_median', revision))
        return dict(measurement=self.object(object_id, snapshot_id, revision),
                    source=obs.provenance(), selected=int(mask.sum()), valid=len(points),
                    association='caller supplied, unverified')

    def object_history(self, object_id, snapshot_id=None):
        """Order by measurement time, then snapshot and within-frame revision."""
        keys = sorted((k for k in self._objects if k[0] == object_id and
                       (snapshot_id is None or k[1] == snapshot_id)),
                      key=lambda k: (self._objects[k]['time_s'], k[1], k[2]))
        if not keys:
            raise ValueError('unknown_object_snapshot')
        return [copy.deepcopy(self._objects[key]) for key in keys]

    def measured_relation(self, object_a, object_b, snapshot_id):
        """Return a same-snapshot relative vector, without semantic labels."""
        a = self.object(object_a, snapshot_id)
        b = self.object(object_b, snapshot_id)
        if not (a['visible'] and b['visible']):
            raise ValueError('unobserved_object')
        if (a['state_id'], a['time_s'], a['frame']) != (b['state_id'], b['time_s'], b['frame']):
            raise ValueError('unmatched_object_state')
        delta = (np.asarray(b['position_m']) - np.asarray(a['position_m'])).tolist()
        return dict(snapshot_id=snapshot_id, state_id=a['state_id'], time_s=a['time_s'],
                    frame=a['frame'], from_object=object_a, to_object=object_b,
                    sources=[v["source"] for v in (a,b)],
                    revisions=[v["revision"] for v in (a,b)],
                    vector_m=delta, distance_m=float(np.linalg.norm(delta)),
                    semantic_relation=None,
                    uncertainty='measured centers; no support, containment or task relation inferred')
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
