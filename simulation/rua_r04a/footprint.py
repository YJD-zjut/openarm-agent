"""Optional support-frame measurement on caller-selected foreground. No privileged IDs."""
import hashlib
import cv2
import numpy as np


def footprint(obs,mask,support_axes):
    axes=np.asarray(support_axes,float)
    if (axes.shape!=(3,3) or not np.allclose(axes.T@axes,np.eye(3))
            or not np.isclose(np.linalg.det(axes),1)):
        raise ValueError('support_basis')
    kept,mad=obs.view.inliers(mask)
    points=obs.view.xyz[kept]@axes
    rectangle=cv2.minAreaRect(np.ascontiguousarray(points[:,:2],dtype=np.float32))
    corners=cv2.boxPoints(rectangle).astype(float)
    edges=np.diff(corners[:3],axis=0)
    spans=np.linalg.norm(edges,axis=1)
    if min(spans)<=0:raise ValueError('degenerate_projection')
    directions=(edges/spans[:,None])@axes[:,:2].T
    low,high=points[:,2].min(),points[:,2].max()
    return dict(source=obs.provenance(),opencv=cv2.__version__,
        region_id=hashlib.sha256((obs.identity.snapshot_id+obs.identity.camera).encode()+mask.tobytes()).hexdigest(),
        support_axes=axes.tolist(),visible_center_m=(axes@np.r_[rectangle[0],(low+high)/2]).tolist(),
        visible_height_m=float(high-low),visible_spans_m=spans.tolist(),directions=directions.tolist(),
        pixels=len(points),depth_mad_m=float(mad),identity=None,action_permission=False,
        limitation='Projected visible bounds, sensitive to mask leakage and occlusion. Axes unordered, signs arbitrary. No hidden size or grasp pose inferred.')


class SupportProjection:
    """Explicitly requested geometry only. Assumes the calibrated simulation support."""
    def setup(self):
        cfg,tools,goal,budget=super().setup()
        f,=[t['function'] for t in tools if t['function']['name']=='visible_regions']
        f['parameters']['properties']['support_projection']=dict(type='boolean',
            description='可选，同时测量同一掩膜在仿真桌面坐标系的可见包络、轴方向与投影中点。轴符号及遮挡不定，不是抓取位姿。')
        return cfg,tools,goal,budget

    def call(self,s,n,a,ev):
        if n!='visible_regions' or 'support_projection' not in a:
            return super().call(s,n,a,ev)
        from model import axes
        args=dict(a)
        if not args.pop('support_projection'):
            return super().call(s,n,args,ev)
        s.current(args['snapshot_id'])
        obs=s.cameras_by_id[s.snap,args['camera']]
        r=obs.region_evidence(args['box'],s.snap,measure_mask=lambda o,m:footprint(o,m,axes))
        return dict(source=r['source'],box=args['box'],regions=r['regions'],backend=r['backend'],
                    support_source='OpenArm simulation static table frame, not measured object attitude')
