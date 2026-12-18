"""Read-only queries shared by OpenArm and Panda. No task or evaluator inputs."""
import hashlib
import json
import numpy as np


def region(memory, obs, mask, current_state, surfaces=()):
    """Correspondences to *all* same-view surface centres. No auto selection."""
    i = obs.identity
    if memory._observations.get((i.snapshot_id,i.camera)) is not obs:
        raise ValueError('observation_identity')
    mask = np.asarray(mask)
    if mask.dtype.kind!='b' or mask.shape!=obs.view.valid.shape:
        raise ValueError('region_mask')
    key = hashlib.sha256((i.snapshot_id+i.camera).encode()+mask.tobytes()).hexdigest()
    out = dict(region_id=key,source=obs.provenance(current_state),
               selected=int(mask.sum()),valid=int((mask & obs.view.valid).sum()),
               visible_median_m=None,correspondence=[],identity=None,
               limitation='visible subset only; centre overlap is not identity or grasp permission')
    if out['valid']:
        rec=memory.record_region(key,i.snapshot_id,i.camera,mask)
        out['visible_median_m']=rec['measurement']['position_m']
        out['visible_extent_m']=rec['measurement']['visible_extent_m']
    for j,s in enumerate(surfaces):
        u,v=np.floor(s['uv']).astype(int)
        if not (0<=u<mask.shape[1] and 0<=v<mask.shape[0]):
            raise ValueError('surface_pixel')
        offset=None
        if obs.view.valid[v,u]:
            offset=float(np.linalg.norm(obs.view.xyz[v,u]-s['top']))
        out['correspondence'].append(dict(index=j,centre_in_mask=bool(mask[v,u]),
                                         centre_depth_to_top_m=offset))
    return out


def state(memory, snapshot_id, camera, current_state, pixel=None):
    obs=memory._observations[snapshot_id,camera]
    i=obs.identity
    info=dict(source=obs.provenance(current_state),body=memory.body(i.state_id),
              support=None,holding=None)
    if pixel is not None:
        info['surface']=memory.surface_relation(snapshot_id,camera,pixel)
    return info
