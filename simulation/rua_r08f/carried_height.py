"""Observation-only height readback over the original calibrated work surface.

Use ORA's unthickened surface index in table coordinates and the existing
D435/FK transfer. There is no grip predicate, release gate, or body mutation.
"""
from dataclasses import replace
from time import monotonic_ns
from hashlib import sha256
import numpy as np
from model import axes
from rua_r08m.foundation.plane import offset
from .support_map import ORIGIN
from .landing_depth import prior,validate,table_optics
from .upstream.ora.depth_world import Scene,PUBLIC_DEPTH_VOXEL_V1,_back_project
from .upstream.ora.depth_world_inputs import DepthCamera
from .wrist_transfer import Transfer
from .visibility_support import describe
from .cell_view import exact


class PlaneReading(Scene):
    """Use only the upstream surface methods on measured table-frame points.

    Centre the neighborhood at this body's TCP. Do not use the upstream
    Franka hand origin, holding directive, carved voxels or collision spheres.
    """
    def __init__(self,frame):
        self.parameters=replace(PUBLIC_DEPTH_VOXEL_V1,
            grid_center_base_m=(0.,0.,.25),fingertip_m=0.,finger_span_m=0.)
        limit=self.parameters.max_depth_m
        _,z,T=frame
        intr=table_optics(validate(T))[0]
        cam=DepthCamera('d415',z,intr,T,(0.,limit))
        base=np.eye(4)
        base[:3,:3]=axes.T
        base[:3,3]=-axes.T@ORIGIN
        points,_=_back_project(cam,base,self.parameters)
        self._index_surface(points)
        self.to_table=base

    def local(self,tcp):
        surface=self.support(self.to_table@validate(tcp))
        # ORA may fall back to the entire grid. Do not represent that as
        # sight of a nearby plane, or a nearby plane as support under load.
        if surface and surface['window']=='local':
            return dict(above_desk_mm=round(surface['z_m']*1000,2),columns=surface['columns'],
                        within_mm=round(self.parameters.support_window_m*1000))


def readback(snapshot,frame,src,region):
    if src is None or region is None:return
    op,close=src
    origin,points,item=region
    if (points.ndim!=2 or points.shape!=(item['pixels'],3) or item['edge'] or
            sha256(points.tobytes()).hexdigest()!=origin['xyz_sha256'] or
            not np.isfinite(item['height']) or item['height']<=0):
        raise ValueError('invalid wrist extent')
    a=op['alignment']
    t=snapshot['clock']['sample_s']
    if (not op['actual_before']['sim_time']<=origin['at']<=close['initial_time']
            or not op['actual_after']['sim_time']<=t
            or t!=snapshot['body_measurement']['sim_time']
            or snapshot['operation_number']<op['operation_number']
            or origin['attempt']!=op['attempt_id'] or origin['snapshot']!=a['snapshot_id']
            or not exact(a['estimate']['d435'],item)):
        raise ValueError('wrong wrist anchor')
    if (not np.isfinite(snapshot['slide_m']) or not np.isfinite(close['plane_reference']['slide_m'])
            or not np.isfinite(t) or frame[1].ndim!=2 or frame[0].shape!=(*frame[1].shape,3)):
        raise ValueError('invalid readback')
    T=validate(snapshot['tcp_pose']['T_base_tcp'])
    A=validate(close['actual_tcp'])
    ref=close['plane_reference']
    change=offset(T)-offset(A)
    move=Transfer(points,item['rgb'],A,A)
    optical=move.compare(frame,T)
    # Translate the measured top down to the original support, then
    # propagate that inferred footprint rigidly at the measured TCP.
    old=points-item['height']*axes[:,2]
    floor=(old-A[:3,3])@A[:3,:3]@T[:3,:3].T+T[:3,3]
    z=(floor-ORIGIN)@axes[:,2]
    return dict(close_operation=op['operation_number'],close_s=round(ref['at_s'],6),
                wrist_snapshot=origin['snapshot'],measured_s=round(t,6),
                tcp_above_desk_mm=round(1000*offset(T),2),
                tcp_rise_from_close_mm=round(1000*change,2),
                slider_change_mm=round(1000*(snapshot['slide_m']-ref['slide_m']),3),
                measured_top_depth_fit=describe(optical),
                estimated_bottom_above_desk_mm=[round(1000*float(f(z)),2) for f in (np.min,np.max)],
                nearby_d415_level=PlaneReading(frame).local(T),
                scope='Bottom range assumes a rigid upright prism on this desk at close and no slip. '
                      'Nearby depth is not necessarily below it. Support and grip unverified.')


def current(s,snapshot):
    """Called only on an explicit, successful snapshot. Never take another one."""
    if (s.snap!=snapshot['snapshot_id'] or s.stamp!=s.snap
            or s.d.time!=snapshot['clock']['sample_s'] or len(s.ops)!=snapshot['operation_number']):
        raise ValueError('unbound snapshot')
    return readback(snapshot,s.frames['d415'],prior(s.ops,s.stages,s.d.time),s.region)


def present(measurement):
    """Keep the measured rise even when there is no usable depth match."""
    if measurement is None:return
    item=measurement.copy()
    if item['measured_top_depth_fit'] in ('follows_tcp','only_tcp_visible'):
        item['if_no_slip_bottom_above_desk_mm']=item.pop('estimated_bottom_above_desk_mm')
    else:
        item.pop('estimated_bottom_above_desk_mm')
        item['scope']='Inconclusive or contrary depth. TCP motion alone cannot establish object height or support.'
    return item


def attach(runtime,cid,value):
    from rua_r08m.foundation.native import query_state
    s=runtime.sim
    if (not value.get('snapshot_id') or value.get('execution_unknown') or runtime.terminal
            or runtime.owner.busy or runtime.owner.isolated or s.locked):
        return value
    original=runtime.receipts[cid]
    if not exact(original,{k:v for k,v in value.items() if not k.startswith('_')}):
        raise RuntimeError('unbound snapshot receipt')
    before=query_state(s)
    start=monotonic_ns()
    error=None
    try:
        view=present(current(s,original))
    except (ArithmeticError,RuntimeError,KeyError,AttributeError,TypeError,ValueError,
            IndexError,np.linalg.LinAlgError) as exc:
        view=None
        error=type(exc).__name__
    if query_state(s)!=before:raise RuntimeError('height read changed the body')
    runtime.emit('height_read',cid=cid,snapshot=original['snapshot_id'],started_ns=start,
                 elapsed_ns=monotonic_ns()-start,error=error,attached=view is not None)
    if view is None:return value
    runtime.receipts[cid]=dict(original,height_readback=view)
    return dict(value,height_readback=view)
