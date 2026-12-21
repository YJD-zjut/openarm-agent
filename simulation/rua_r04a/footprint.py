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
