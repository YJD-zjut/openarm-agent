"""Compare two selected visible surfaces. No object association or action authority."""
import numpy as np
from scipy.spatial.transform import Rotation


def measure(regions, region_id):
    obs=regions.obs
    mask=regions.mask(region_id)
    xyz=obs.view.xyz[mask & obs.view.valid]
    body=obs.body
    if obs.identity.frame!='base' or not body.get('body_id'):
        raise ValueError('need base frame and body')
    tcp=np.asarray(body['tcp_m'],float)
    q=np.asarray(body['quat_xyzw'],float)
    if tcp.shape!=(3,) or q.shape!=(4,) or not np.isfinite(tcp).all() or not np.isfinite(q).all() or not np.isclose(q@q,1):
        raise ValueError('invalid capture pose')
    if not len(xyz) or not np.isfinite(xyz).all():
        raise ValueError('no usable visible surface')
    center=np.median(xyz,axis=0)
    return dict(region=region_id,source=obs.identity.__dict__,body=body['body_id'],
                query=regions.description,valid=len(xyz),pixels=int(mask.sum()),
                base_m=center.tolist(),tcp_m=tcp.tolist(),quat_xyzw=q.tolist(),
                contacts=body.get('finger_contacts'),visible_extent_m=np.ptp(xyz,axis=0).tolist())


def compare(before, before_id, after, after_id, *, first_run, second_run):
    if not first_run or first_run!=second_run:
        raise ValueError('different or missing run')
    a,b=measure(before,before_id),measure(after,after_id)
    i,j=a['source'],b['source']
    if (a['body']!=b['body'] or i['source']!=j['source'] or
            j['time_s']<=i['time_s'] or i['state_id']==j['state_id']):
        raise ValueError('incompatible or unordered states')
    def rotation(row):return Rotation.from_quat(row['quat_xyzw'])
    initial=np.array(a['base_m'])
    local=rotation(a).inv().apply(initial-a['tcp_m'])
    predicted=rotation(b).apply(local)+b['tcp_m']
    final=np.array(b['base_m'])
    return dict(first=a,second=b,run=first_run,dt_s=j['time_s']-i['time_s'],
                surface_delta_base_m=(final-initial).tolist(),
                tcp_delta_base_m=(np.array(b['tcp_m'])-a['tcp_m']).tolist(),
                fixed_to_hand_prediction_base_m=predicted.tolist(),
                difference_from_hand_prediction_m=float(np.linalg.norm(final-predicted)),
                difference_from_static_prediction_m=float(np.linalg.norm(final-initial)),
                same_object=None,load_transfer=None,dispatch_authorization=None,
                scope='Visible coordinate medians only. Viewpoint, occlusion and segmentation can shift them even on a rigid object.')
