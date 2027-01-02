"""Measured tabletop around body-only samples. Never selects an action.

Ravens' heightmap at the end of an actual lift. Use both calibrated depth
frames of that single exposure. No object masks, truth scene, camera labels,
payload, contact or success criterion. A top rectangle can be incomplete.
"""
from hashlib import sha256
from io import BytesIO
import math
import cv2
import numpy as np
from model import axes,table,half
from rua_r08m.foundation.signals import check_source
from .area import _bank
from .packet import depth
from .upstream.ravens_heightmap import get_pointcloud,transform_pointcloud,get_heightmap

PIXEL=.003125  # Ravens task.py
BAND=.003      # general09 visible patch relief, a description only
ORIGIN=table+axes[:,2]*half[2]


def heightmap(z,K,T):
    if (z.ndim!=2 or K.shape!=(3,3) or T.shape!=(4,4) or
            not np.isfinite(T).all() or not np.isfinite(K).all() or
            min(K[0,0],K[1,1])<=0 or not np.allclose(T[3],[0,0,0,1])):
        raise ValueError('uncalibrated frame')
    # Intrinsics stored by exposure already include the pixel centre shift.
    valid=np.isfinite(z)&(z>0)
    xyz=get_pointcloud(np.where(valid,z,0),K)
    A=np.eye(4)
    A[:3,:3]=axes.T@T[:3,:3]
    A[:3,3]=axes.T@(T[:3,3]-ORIGIN)
    xyz=transform_pointcloud(xyz,A)
    xyz[~valid]=np.nan
    # Separate occupancy from depth. Zero height can be a genuine table
    # return as well as a hole. Never fill an unseen cell by interpolation.
    bounds=np.array([[-half[0],half[0]],[-half[1],half[1]],[-BAND,np.inf]])
    h,c=get_heightmap(xyz,valid[...,None],bounds,PIXEL)
    return np.where(c[...,0],h-BAND,-np.inf)


def cell(xy):
    v=np.asarray(xy,dtype=float)-ORIGIN[:2]
    uv=np.linalg.solve(axes[:2,:2],v)
    return np.floor((uv+half[:2])/PIXEL).astype(int)


def describe(h,points,span):
    if (len(span)!=2 or not np.isfinite(span).all() or min(span)<=0 or max(span)>.22
            or tuple(h.shape)!=tuple(np.rint(2*half[1::-1]/PIXEL).astype(int))):
        raise ValueError('invalid support or observed patch')
    # Same diagonal enclosure as Ravens. Expand to an odd number of pixels
    # centred on the queried cell, plus half a cell for XY quantization.
    r=math.ceil(math.hypot(*span)/(2*PIXEL))
    size=2*r+1
    seen=np.isfinite(h)
    level=seen & (np.abs(h)<=BAND)
    raised=seen & (h>BAND)
    if np.any(seen & ~(level|raised)):
        raise ValueError('out of range depth')
    margin=cv2.distanceTransform(np.pad(level.astype(np.uint8),1),cv2.DIST_C,3)[1:-1,1:-1]
    def count(v):
        return cv2.boxFilter(v.astype(np.float32),-1,(size,size),normalize=False,
                             borderType=cv2.BORDER_CONSTANT)
    low,high=count(level),count(raised)
    result=[]
    for x,y,edge in points:
        j,i=cell([x,y])
        if not (0<=i<h.shape[0] and 0<=j<h.shape[1]):
            raise ValueError('sample outside calibrated table')
        # The largest fully observed tabletop square about the actual XY
        # can be smaller than one centred exactly on the grid cell.
        width=max(0,2*(int(margin[i,j])-1))*PIXEL
        a,b=int(low[i,j]),int(high[i,j])
        n=size*size
        if not 0<=a+b<=n:raise ValueError('inconsistent map')
        result.append([x,y,edge,round(1000*width,1),a,b,n-a-b])
    return dict(cell_mm=1000*PIXEL,band_mm=1000*BAND,window_cells=size*size,
                window_side_mm=round(1000*PIXEL*size,2),rows=result)


def measured(run,cid,receipt,upper,lower,wrist,*,inspect=None,proposal=None):
    pub=receipt['feedback_end']
    source=pub['evidence_id']
    folder,meta=check_source(run,source)
    last=receipt['motion_readback']
    if (receipt.get('status')!='completed' or receipt.get('partial') is not False
            or receipt.get('halted') is not False or receipt.get('execution_unknown')
            or receipt.get('dispatched') is False or receipt['stages'][-2:]!=['close','lift']
            or meta['call_id']!=cid or meta['public']!=pub or pub['phase']!='after_return'
            or receipt['attempt_id']!=pub['attempt_id'] or not pub['attempt_id']
            or receipt['operation_number']!=pub['operation'] or not wrist or wrist['edge']
            or not 0<lower<=upper or round(last['end_s'],6)!=pub['sim_s']
            or last['observed_end']['slider_mm']!=pub['slider_mm']
            or last['observed_end']['tcp_base_m']!=pub['tcp_base_m']):
        raise ValueError('unbound lift observation')
    return mapped(folder,meta,upper,lower,wrist,inspect=inspect,proposal=proposal)


def mapped(folder,meta,upper,lower,wrist,*,inspect=None,proposal=None):
    pub=meta['public']
    source=pub['evidence_id']
    maps=[]
    for name in ('d415','d435'):
        raw=(folder/(name+'.npz')).read_bytes()
        if sha256(raw).hexdigest()!=meta['views'][name]['packet_sha256']:
            raise ValueError('packet changed')
        with np.load(BytesIO(raw),allow_pickle=False) as packet:
            maps.append(heightmap(depth(packet),packet['K'],packet['T_base_camera']))
    q=(*meta['q_rad'],pub['slider_mm']*.001)
    fused=np.maximum(*maps)
    if proposal is None:
        bank=_bank(q,float(upper),float(lower))
    else:
        from .area import sweep
        bank=sweep(q,float(upper),float(lower),proposal(fused,wrist['span']))
    report=describe(fused,bank['base_xy_m_and_nearest_edge_mm'],wrist['span'])
    if inspect is not None:inspect(fused,wrist['span'])
    return dict(source=source,checked=bank['checked'],**report,
        columns='Base XY m, nearest edge mm, visible level square side mm, level/raised/unknown counts',
        scope='Historical D415+D435 after lift. Body-only IK and arm/desk sweep. Window from wrist '
              'top diagonal. Raised includes hand. No load, object clearance or support guarantee. '
              'Other points remain possible. No action authorization.')
