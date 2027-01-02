"""Project real visible tops onto the table during a carry.

Ravens grid and rigid frame composition, using only calibrated public depth
and measured arm motion. No inferred cells in holes. A change matters when
the measured surfaces share a resolved region, not just a single boundary bin.
"""
import cv2
import numpy as np
from general09 import patches
from model import axes,half,table,K
from vision import project
from .upstream.ravens_heightmap import get_heightmap
from .target_track import ASSOCIATION_M,compatible
from .support_map import PIXEL,ORIGIN
from .landing_view import LandingView
from .clearance_view import distance_mm,polygon


def footprint(points):
    if len(points)==0 or not np.isfinite(points).all():
        raise ValueError('invalid observed points')
    xyz=(points-ORIGIN)@axes
    bounds=np.array([[-half[0],half[0]],[-half[1],half[1]],[0.,np.inf]])
    _,occupied=get_heightmap(xyz,np.ones((len(xyz),1),dtype=np.uint8),bounds,PIXEL)
    return occupied[...,0]


def overlap(source,visible):
    cells=cv2.bitwise_and(source,visible)
    # A directly observed interior cell must survive a one-cell border.
    # Adjacent surfaces can occupy a single bin due to quantization alone.
    inside=cv2.erode(cells,np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)
    return dict(shared_cells=int(cells.sum()),interior_cells=int(inside.sum()),grid_mm=1000*PIXEL)


class LandingArea(LandingView):
    history=None

    def __init__(self,frame,source,at,tcp,point,goal):
        super().__init__(frame,source,at,tcp,point)
        T=np.asarray(goal)@self.inv
        if T.shape!=(4,4) or not np.isfinite(T).all():
            raise ValueError('missing carry reference')
        self.projected={}
        if not self.anchors:return
        # Same optical convention as general09.patches. Carry is followed by
        # lowering at constant nominal XY, with no inferred motion of neighbors.
        xyz=project(frame[1],frame[2],K['d415'])
        for _,tr,mask,_ in self.anchors:
            self.projected[tr.index]=footprint(xyz[mask]@T[:3,:3].T+T[:3,3])

    def observe(self,frame,sid,at,tcp):
        if not sid or at<=self.last or not np.allclose(self.camera,frame[2],atol=1e-10,rtol=0):
            raise ValueError('unbound landing sample')
        self.last=at
        transfer=np.asarray(tcp)@self.inv
        if not np.isfinite(transfer).all():raise ValueError('invalid motion')
        out=dict(anchor=self.source,evidence_id=sid,sim_s=at,base_xy_m=self.point,
                 previous_table_observed=self.level,status='unresolved',candidates=[])
        if not self.anchors:return out
        now=patches(frame,'d415',members=(members:=[]))
        moving=[]
        changed=[]
        for old,tr,k,depth in self.anchors:
            viable=[j for j,v in enumerate(now) if compatible(old,v,tr.anchor)]
            if len(viable)!=1:continue
            j=viable[0]
            v=now[j]
            if sum(compatible(b,v,t.anchor) for b,t,_,_ in self.anchors)!=1:continue
            pred=(transfer@np.r_[old['top'],1.])[:3]
            gap=float(np.linalg.norm(pred-v['top']))
            shift=float(np.linalg.norm(pred-old['top']))
            z=frame[1][k]
            far=int(np.count_nonzero(np.isfinite(z)&(z>0)&(z-depth>ASSOCIATION_M)))
            row=dict(index=tr.index,current=j,rays=len(depth),farther=far,
                     rigid_gap_mm=1000*gap,expected_travel_mm=1000*shift)
            out['candidates'].append(row)
            if shift<=ASSOCIATION_M:continue
            if gap<=ASSOCIATION_M:
                moving.append((tr.index,j))
            elif far>len(depth)/2:
                changed.append((tr.index,j))
        out.update(co_moving=moving,other_changes=changed)
        if self.history is not None:
            self.history.observe(frame,out,now,members)
        if len(moving)!=1 or not changed:return out
        ref,cargo=moving[0]
        xyz=project(frame[1],frame[2],K['d415'])
        hits=[]
        for origin,j in changed:
            if j==cargo or ref==origin:continue
            v=now[j]
            if v['height']>=now[cargo]['height']:continue
            stat=overlap(self.projected[ref],footprint(xyz[members[j]]))
            if stat['interior_cells']:
                hits.append(dict(source_index=origin,observed_top_m=v['top'],observed_span_m=v['span'],
                                 edge_mm=distance_mm(self.point,[polygon(v)])[0],**stat))
        if len(hits)==1:
            out.update(status='new_surface_in_landing_area',**hits[0])
        return out
