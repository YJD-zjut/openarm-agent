"""Positive, partial depth evidence in a previously observed landing region.

Only a measured wrist region, a calibrated, stationary D415 and actual FK.
No segmentation of the new obstacle, object identity, contacts or ground truth.
The earlier top of the assumed rigid box determines the region to monitor,
not a claim of grasp or clearance. Unseen cells never become free evidence.
"""
from hashlib import sha256
from io import BytesIO
import json
import re
import cv2
import numpy as np
from PIL import Image
from general09 import patches
from model import axes,half,K
from rua_r08m.foundation.plane import offset
from rua_r08m.visible_change import frozen
from .cell_view import exact
from .carry_pixels import validate
from .landing_area import footprint
from .support_map import heightmap,PIXEL,ORIGIN,BAND
from .target_track import table_optics,ASSOCIATION_M
from .upstream.ora.depth_world import PUBLIC_DEPTH_VOXEL_V1,_back_project
from .upstream.ora.depth_world_inputs import DepthCamera
from .visibility_support import describe
from .wrist_transfer import Transfer,wrist_points

MIN_HEIGHT=.018  # general09.patches, above the calibrated tabletop


def prior(previous,stages,start):
    """Walk backwards only through reconciled no-motion or carry-only returns."""
    for op in reversed(previous):
        if (op.get('halted') or op.get('execution_unknown') or not op.get('attempt_id')
                or op['actual_after']['sim_time']>start):
            return
        if op['tool']=='place_on_support':
            if op['status']!='stopped' or op['stages'] not in ([],['carry']):return
            continue
        if (op['tool']!='execute_grasp_attempt' or op['status']!='completed' or op.get('partial')
                or op['stages'][-2:]!=['close','lift']):return
        a,b=(op[k]['sim_time'] for k in ('actual_before','actual_after'))
        steps=[v for v in stages if a<=v['initial_time']<b]
        if [v['label']for v in steps]!=op['stages']:return
        close=steps[-2]
        ref=close.get('plane_reference') or {}
        if (not ref.get('applied') or ref.get('source')!='encoder FK, calibrated table'
                or not ref['same_table_hypothesis'] or ref['at_s']!=close['finished_time']
                or abs(offset(validate(close['actual_tcp']))-ref['estimated_offset_m'])>1.e-10):
            return
        if any(v['label'] not in ('idle_hold','carry') for v in stages
               if b<=v['initial_time']<start):return
        return op,close


def read_anchor(get,run,op,close):
    sid=op['alignment']['snapshot_id']
    if not re.fullmatch('[a-f0-9]{32}',sid):raise ValueError('invalid wrist source')
    item=op['alignment']['estimate']['d435']
    if not item or item['edge']:return
    meta=json.loads(get(sid+'.json'))
    v=meta['frames']['d435']
    stem=sid+'d435'
    c=v['components']
    if (meta['run_id']!=run or meta['operation_number']!=op['operation_number']
            or meta['snapshot_id']!=sid or v['camera_name']!='d435' or v['revision']!=stem
            or v['sim_time']!=meta['sim_time'] or not c['aligned'] or c['intrinsics']!=K['d435']
            or c['image']!=stem+'.png' or c['depth_m']!=stem+'.npy'
            or not op['actual_before']['sim_time']<=meta['sim_time']<=close['initial_time']):
        raise ValueError('unbound wrist exposure')
    png,z=get(stem+'.png'),get(stem+'.npy')
    f=(np.asarray(Image.open(BytesIO(png))),np.load(BytesIO(z),allow_pickle=False),
       validate(v['T_base_optical']))
    views=patches(f,'d435',members=(masks:=[]))
    if not exact(views,json.loads(get(sid+'.surfaces.json'))['d435']):
        raise ValueError('wrist observations changed')
    index,=[i for i,r in enumerate(views) if exact(r,item)]
    pts=wrist_points(f,masks[index],item)
    return dict(snapshot=sid,attempt=op['attempt_id'],at=meta['sim_time'],
                image=sha256(png).hexdigest(),depth=sha256(z).hexdigest()),pts,item


def raised(z,before,K0,T,upper):
    """Original ORA metric depth back-projection, then tabletop coordinates."""
    if z.shape!=before.shape:raise ValueError('changed sensor shape')
    limit=PUBLIC_DEPTH_VOXEL_V1.max_depth_m
    fresh=(np.isfinite(z)&(z>0)&np.isfinite(before)&(before<=limit)&(before-z>ASSOCIATION_M))
    obs=DepthCamera('d415',np.where(fresh,z,0.),K0,T,(0.,limit))
    points,_=_back_project(obs,np.eye(4),PUBLIC_DEPTH_VOXEL_V1)
    h=(points-ORIGIN)@axes[:,2]
    return points[(h>MIN_HEIGHT)&(h<upper)]


def interior(v):
    return cv2.erode(v,np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)


class LandingDepth:
    @classmethod
    def bind(cls,get,run,previous,stages,frame,sid,at,start,goal):
        src=prior(previous,stages,at)
        if src is None:return
        op,close=src
        anchor=read_anchor(get,run,op,close)
        if anchor is None:return
        return cls(frame,sid,at,start,goal,close['actual_tcp'],*anchor)

    def __init__(self,frame,sid,at,start,goal,close,anchor,points,item):
        if not sid or not np.isfinite(at) or not 0<item['height']<.18:
            raise ValueError('invalid landing origin')
        self.sid=sid
        self.last=at
        self.source=anchor
        self.move=Transfer(points,item['rgb'],close,start)
        self.camera=frozen(validate(frame[2]))
        self.K=table_optics(self.camera)[0]
        self.before=frozen(frame[1])
        grid=heightmap(self.before,self.K,self.camera)
        self.mask=footprint(self.move.predict(validate(goal)))&(np.abs(grid)<=BAND)
        # Same support hypothesis as the optical preview. Project a lower
        # bound from each measured pixel and subtract a depth tolerance.
        floor=points-item['height']*axes[:,2]
        close=validate(close)
        self.bottom=frozen((floor-close[:3,3])@close[:3,:3])
        self.seen=set()
        self.last_interior=np.zeros_like(self.mask)
        self.last_key=None

    def observe(self,frame,key,at,tcp):
        if (not key or key==self.sid or key in self.seen or not np.isfinite(at) or at<=self.last
                or not np.allclose(self.camera,validate(frame[2]),atol=1.e-10,rtol=0)):
            raise ValueError('unbound depth history')
        A=validate(tcp)
        estimate=self.move.compare(frame,A,intr=self.K)
        basis=describe(estimate)
        upper=float(np.min((self.bottom@A[:3,:3].T+A[:3,3]-ORIGIN)@axes[:,2]))-ASSOCIATION_M
        points=raised(frame[1],self.before,self.K,self.camera,upper)
        crossed=footprint(points)&self.mask if len(points) else np.zeros_like(self.mask)
        inside=interior(crossed)
        repeated=inside&self.last_interior
        hit=bool(repeated.any() and basis=='follows_tcp')
        out=dict(wrist=self.source,status=basis,reading=estimate,ceiling_mm=upper*1000,
                 table_cells=int(self.mask.sum()),shared_cells=int(crossed.sum()),
                 interior_cells=int(inside.sum()),grid_mm=1000*PIXEL,
                 previous=self.last_key,repeated_interior=int(repeated.sum()),conflict=hit)
        if hit:
            j,i=np.nonzero(repeated)
            u=(i+.5)*PIXEL-half[0]
            v=(j+.5)*PIXEL-half[1]
            point=ORIGIN+axes@np.array([u[0],v[0],0.])
            out['witness_table_xy_m']=point[:2].tolist()
        self.seen.add(key)
        self.last_key=key
        self.last_interior=inside
        self.last=at
        return out
