"""Same-exposure visible component. No object IDs, simulator queries or actuation."""
import json
import cv2
import numpy as np
from viewpoint10 import MetricView
from rua_r04.stream import components
from rua_r07b.spatial import pad_bounds


def visible(rgb,z,K,T,q,hand,world):
    x,y=q['x'],q['y']
    seed=cv2.cvtColor(rgb[y:y+1,x:x+1],cv2.COLOR_RGB2HSV)[0,0].tolist()
    labels,ids,_=components(rgb,seed)
    key=labels[y,x]
    if key not in ids:
        raise ValueError('no supported seed component')
    mask=labels==key
    view=MetricView(rgb,z,T,dict(fx=K[0,0],fy=K[1,1],ppx=K[0,2]+.5,ppy=K[1,2]+.5),
                    q['snapshot_id'],q['camera'],'libero','world')
    if not view.valid[y,x] or not np.array_equal(view.xyz[y,x],world):
        raise ValueError('sample mismatch')
    valid=mask & view.valid & np.isfinite(view.xyz).all(2)
    points=view.xyz[valid]
    inner=cv2.erode(mask.astype("uint8"),np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0).astype(bool)
    core=view.xyz[inner & valid]
    jaw=np.asarray(hand['jaw_axis_world'])
    if not np.isfinite(jaw).all() or not np.isclose(np.linalg.norm(jaw),1):
        raise ValueError('unknown jaw axis')
    along=(points-np.asarray(hand['site_world_m']))@jaw
    yy,xx=np.where(mask)
    return dict(pixel_bounds_xyxy=[int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())],
        pixels=int(mask.sum()),depth_samples=len(points),
        seed_on_rim=not bool(inner[y,x]),inner_pixels=len(core),
        inner_world_min_max_m=np.round([core.min(0),core.max(0)],5).tolist() if len(core) else None,
        clipped_by_frame=bool(mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any()),
        world_xyz_min_m=points.min(0).round(5).tolist(),world_xyz_max_m=points.max(0).round(5).tolist(),
        along_jaw_from_TCP_m=np.round([along.min(),along.max()],5).tolist(),
        inner_high_minus_lowest_pad_m=round(float(core[:,2].max()-pad_bounds(hand)[0,2]),5) if len(core) else None,
        scope='Connected similar colour. Inner excludes 1px rim. Depth edges can distort extrema, may split or merge objects. Hidden sides unknown. Bounds are not identity, full extent, contact or target.')


class RegionRead:
    @property
    def model_tools(self):
        tools=super().model_tools  # SpatialRead returns a deep copy
        for tool in tools:
            f=tool['function']
            if f['name']=='surface_point':
                f['description']+=' Includes visible connected colour bounds and projection along the current jaw axis when available.'
        return tools

    def feedback(self,cid,result):
        if (result.get('status')=='read' and 'world_m' in result and 'query' in result
                and not self.unknown and not self.log.inflight):
            q=result['query']
            sn=self.snapshot
            state=self.current()
            if (sn and sn['snapshot_id']==q.get('snapshot_id') and
                    state['id']==sn['state_id']==result.get('state_id')):
                try:
                    d=self.arm.data
                    hand=json.loads(str(d['hand']))
                    if hand['time']!=state['time'] or hand['time']!=result['measured_sim_s']:
                        raise ValueError('stale')
                    c=q['camera']
                    region=visible(d[c],d[c+'_z'],d[c+'_K'],d[c+'_T'],q,hand,result['world_m'])
                except (KeyError,TypeError,ValueError,IndexError,cv2.error) as ex:
                    region={'unknown':str(ex) if isinstance(ex,ValueError) else type(ex).__name__}
                result=dict(result,visible_region=region)
        return super().feedback(cid,result)
