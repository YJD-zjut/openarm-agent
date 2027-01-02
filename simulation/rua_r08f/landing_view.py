"""Check visible entry onto a previously observed table point during carry.

Operate only on the public D415 images, calibrated table, requested XY and
encoder FK. No frame inherits a dispatch capability. Missing, partial or
ambiguous observations do not assert occupancy or clearance.
"""
import numpy as np
from general09 import patches
from model import axes,table
from .target_track import ASSOCIATION_M,PatchTrack,compatible,table_optics
from .support_map import BAND,ORIGIN,cell,heightmap
from .clearance_view import polygon,distance_mm


def at_point(frame,point,item,members):
    """Check an actual pixel of the visible patch, not a fitted box alone."""
    from .upstream.frame_diff import VisualTargetTracker
    xy=np.asarray(point)
    z=ORIGIN[2]+(item['height']-axes[:2,2]@(xy-ORIGIN[:2]))/axes[2,2]
    xyz=axes.T@(np.r_[xy,z]-table)
    pixel=VisualTargetTracker.project_world_to_pixel(xyz,*table_optics(frame[2]))
    if pixel is None:return False
    r,c=map(round,pixel[:2])
    yy,xx=members
    return bool(np.any((yy==r)&(xx==c)))


class LandingView:
    def __init__(self,frame,source,at,tcp,point):
        xyz=np.asarray(tcp,dtype=float)
        if (xyz.shape!=(4,4) or len(point)!=2 or not np.isfinite(point).all()
                or not np.isfinite(xyz).all() or not source):
            raise ValueError('invalid carry reference')
        self.inv=np.linalg.inv(xyz)
        self.source=source
        self.point=list(point)
        self.last=at
        self.camera=frame[2].copy()
        z=frame[1]
        grid=heightmap(z,table_optics(frame[2])[0],self.camera)
        self.seen_level=np.abs(grid)<=BAND
        col,row=cell(point)
        self.level=bool(0<=row<grid.shape[0] and 0<=col<grid.shape[1] and abs(grid[row,col])<=BAND)
        self.anchors=[]
        if not self.level:return
        for j,p in enumerate(patches(frame,'d415',members=(members:=[]))):
            if p['edge'] or distance_mm(point,[polygon(p)])[0]<=0:continue
            k=members[j]
            tracker=PatchTrack(frame,source,j,p,k)
            self.anchors.append((p,tracker,k,z[k].copy()))

    def observe(self,frame,sid,at,tcp):
        if (not sid or at<=self.last or not np.allclose(self.camera,frame[2],atol=1e-10,rtol=0)):
            raise ValueError('unbound landing sample')
        self.last=at
        transfer=np.asarray(tcp)@self.inv
        if not np.isfinite(transfer).all():raise ValueError('invalid motion')
        result=dict(anchor=self.source,evidence_id=sid,sim_s=at,base_xy_m=self.point,
                    previous_table_observed=self.level,status='unresolved',candidates=[])
        if not self.anchors:return result
        now=patches(frame,'d415',members=(members:=[]))
        covers=[j for j,v in enumerate(now) if not v['edge'] and
                distance_mm(self.point,[polygon(v)])[0]<0 and at_point(frame,self.point,v,members[j])]
        result['visible_over_point']=len(covers)
        if len(covers)!=1:return result
        j=covers[0]
        v=now[j]
        # Trackers can lose textureless patches. Re-associate only a unique
        # measured surface whose original rays now see farther, as in SurfaceServo.
        for old,tr,k,depth in self.anchors:
            if not compatible(old,v,tr.anchor):continue
            items=[a for a in now if compatible(old,a,tr.anchor)]
            raw=tr.observe(frame,sid,at)
            rigid=(transfer@np.r_[old['top'],1.])[:3]
            gap=float(np.linalg.norm(rigid-v['top']))
            z=frame[1][k]
            far=int(np.count_nonzero(np.isfinite(z)&(z>0)&(z-depth>ASSOCIATION_M)))
            result['candidates'].append(dict(index=tr.index,raw=raw['status'],matches=len(items),
                  rays=len(depth),farther=far,rigid_gap_mm=1000*gap))
        if len(result['candidates'])!=1:return result
        item=result['candidates'][0]
        if (item['matches']==1 and item['farther']>item['rays']/2
                and item['rigid_gap_mm']>1000*ASSOCIATION_M):
            result.update(status='new_surface_at_point',observed_top_m=v['top'],
                          observed_span_m=v['span'],edge_mm=distance_mm(self.point,[polygon(v)])[0])
        return result
