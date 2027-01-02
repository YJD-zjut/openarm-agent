"""Opt-in physical waiting across model requests after an explicit loaded photo.

Use StreamRUA's idle-to-first-line scheduling and its distinction between
an absolute place coordinate and a target reference (0517c9a4, MIT). No
age-based permission, target snapping, epoch-wide cancellation or second
controller. The original absolute XY is immutable. Photographs expire.
"""
from dataclasses import dataclass
from threading import get_ident
from time import monotonic_ns
import numpy as np
from r04a_arguments import reject
from rua_r08m.foundation.native import query_state
from .idle_clock import IdleClock
from .landing_depth import prior,validate,raised,interior,LandingDepth
from .landing_area import footprint,overlap
from .support_map import BAND,cell,heightmap
from .target_track import table_optics
from .cell_view import exact

POINT_CALLS=('place_on_support','check_placement','placement_probes')


def changed(first,second,xy,anchor):
    """Previously visible table cells now covered by higher returns.

    The same positive change test as the in-flight depth monitor. Use a
    translated measured footprint at the current orientation for a preflight
    indication only. The final path and rotation still belong to the planner.
    A missing cell is never called free.
    """
    _,z,T=first
    _,y,U=second
    if not np.allclose(validate(T),validate(U),atol=1.e-10,rtol=0):
        raise ValueError('changed_camera')
    if z.shape!=y.shape or any(not (np.isfinite(q)&(q>0)).any() for q in (z,y)):
        raise ValueError('depth_unavailable')
    intr=table_optics(T)[0]
    before=np.abs(heightmap(z,intr,T))<=BAND
    points=raised(y,z,intr,T,np.inf)
    visible=footprint(points)&before if len(points) else np.zeros_like(before,np.uint8)
    col,row=cell(xy)
    at=bool(0<=row<before.shape[0] and 0<=col<before.shape[1] and visible[row,col])
    # A changed pixel on its own is not a resolved surface.
    if anchor is not None:
        top,tcp=anchor
        shifted=top.copy()
        shifted[:,:2]+=np.subtract(xy,tcp[:2,3])
        mask=footprint(shifted)
        metric=overlap(mask,visible)
    else:metric=None
    center=at and bool(interior(visible)[row,col])
    return dict(new_cells=int(visible.sum()),center=center,estimate=metric,
                changed=bool(center or (metric and metric['interior_cells'])))


def projected(source,region,tcp):
    from .wrist_transfer import Transfer
    if source is None or region is None:return
    op,close=source
    meta,points,item=region
    a=op['alignment']
    if (meta['attempt']!=op['attempt_id'] or meta['snapshot']!=a['snapshot_id']
            or not exact(item,a['estimate']['d435'])):
        raise ValueError('changed_wrist')
    T=validate(tcp)
    A=validate(close['actual_tcp'])
    return Transfer(points,item['rgb'],A,A).predict(T),T


@dataclass(frozen=True)
class Exposure:
    sid: str
    at: float
    number: int
    frame: tuple
    tcp: object


def recheck(old,new,xy,src,region):
    anchor=projected(src,region,new.tcp)
    if new.at<old.at or new.sid==old.sid or old.number!=new.number:
        raise ValueError('inconsistent_exposure')
    if anchor is None or new.at==old.at:
        return dict(mode='depth_only',**changed(old.frame,new.frame,xy,anchor))
    if (old.frame[1].shape!=new.frame[1].shape or
            any(not (np.isfinite(z)&(z>0)).any() for z in (old.frame[1],new.frame[1]))):
        raise ValueError('depth_unavailable')
    goal=validate(new.tcp).copy()
    goal[:2,3]=xy
    tracker=LandingDepth(old.frame,old.sid,old.at,old.tcp,goal,src[1]['actual_tcp'],*region)
    alt=tracker.observe(new.frame,new.sid,new.at,new.tcp)
    # With an effectively stationary hand, an unexpected higher return can
    # be a tall obstacle. Preserve it, even above the conditional bottom.
    stable=alt['status']=='small_motion'
    raw=changed(old.frame,new.frame,xy,anchor) if stable else None
    return dict(mode='rigid_projection',transfer=alt['status'],ceiling_mm=alt['ceiling_mm'],
                interior_cells=alt['interior_cells'],level=alt['table_cells'],stationary=raw,
                changed=bool(alt['interior_cells'] or (raw and raw['changed'])))


class WaitingClock(IdleClock):
    last=None
    expired=None
    latest=None

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.retired=set()

    def observed(self,value):
        r=super().observed(value)
        if self.possible:
            r['clock']['note']+=(' 带物跨请求等待会使快照过期。当前操作号的最近照片用于绝对 XY 放置或探查时，'
                '控制器按需重测，保留 XY。图像索引、选择、计划不续用，可在同一程序中取新图和行动。')
        return r

    def after(self,turn,name,receipt):
        super().after(turn,name,receipt)
        s=self.cell.sim
        v=receipt.get('value') or {}
        if (not self.possible or s.locked or self.cell.terminal or self.cell.owner.isolated
                or v.get('execution_unknown') or v.get('attempt_id')):
            self.last=self.expired=self.latest=None
            return
        if name=='get_robot_snapshot' and v.get('snapshot_id'):
            s.current(v['snapshot_id'])
            if v['clock']['sample_s']!=s.d.time or v['operation_number']!=len(s.ops):
                raise RuntimeError('unbound wait snapshot')
            self.expired=None
            self.latest=Exposure(s.snap,float(s.d.time),len(s.ops),s.frames['d415'],v['tcp_pose']['T_base_tcp'])
        if self.latest and s.snap==self.latest.sid and receipt.get('id'):
            self.last=turn,receipt['id']

    def before_request(self,i):
        c=self.cell
        s=c.sim
        e=self.latest
        if (not self.possible or self.active or not self.last or not e or s.snap is None
                or c.terminal or s.locked or c.owner.isolated):
            return
        turn,cid=self.last
        if (get_ident()!=self.thread or c.active or c.owner.busy or i<=turn or
                e.at!=s.d.time or e.number!=len(s.ops) or s.snap!=e.sid):
            raise RuntimeError('wait ownership or operation changed')
        s.current(e.sid)
        # Keep the raw image and its clock in the archive. Do not leave its
        # plan or pixel handles in the actionable registry during integration.
        self.retired.update((e.sid,*s.plans,*s.previews,*s.targets))
        s.snap=s.stamp=None
        s.plans.clear()
        s.previews.clear()
        s.targets.clear()
        s.latest=None
        self.expired=e
        self.latest=self.last=None
        c.emit('photo_retired',turn=i,cid=cid,source=e.sid,at=e.at,operation=e.number)
        super().after(turn,'get_robot_snapshot',dict(id=cid))

    def check(self,name,args):
        old=self.expired
        if not old:
            if name!='review_snapshot' and any(args.get(k) in self.retired for k in
                                               ('snapshot_id','plan_id','preview_id','contact_ref')):
                reject('stale_snapshot',advice='Use current handles.')
            return
        s=self.cell.sim
        if (name in ('review_snapshot','get_robot_snapshot') or
                name in POINT_CALLS and args.get('snapshot_id')==old.sid and
                old.number==len(s.ops) and args.get('after_operation',old.number)==old.number):
            return
        if (name=='inspect_scene' and not s.snap or
                'snapshot_id' in args and args['snapshot_id']!=s.snap or
                'preview_id' in args and args['preview_id'] not in s.previews or
                'contact_ref' in args and args['contact_ref'] not in s.targets or
                'plan_id' in args and args['plan_id'] not in s.plans):
            reject('stale_snapshot',advice='Use get_robot_snapshot() and current handles in the same program.')

    def dispatch(self,s,name,args,events,call):
        old=self.expired
        if not old or name not in POINT_CALLS or args.get('snapshot_id')!=old.sid:
            return call(s,name,args,events)
        c=self.cell
        write=name=='place_on_support'
        if (get_ident()!=self.thread or s is not c.sim or s.locked or c.terminal or c.owner.isolated
                or not c.owner.busy or self.active or not self.possible or len(s.ops)!=old.number
                or write and args.get('after_operation')!=old.number):
            raise RuntimeError('unbound live measurement')
        key,=[k for k,v in c.owner.calls.items() if v=='committed']
        at=monotonic_ns()
        fresh=False
        if s.snap is None:
            state=query_state(s)
            raw=s.get_robot_snapshot()
            if (raw['snapshot_id']==old.sid or s.snap!=raw['snapshot_id'] or
                    state[1:]!=query_state(s)[1:] or s.d.time<old.at):
                raise RuntimeError('unbound live exposure')
            self.latest=Exposure(s.snap,float(s.d.time),len(s.ops),s.frames['d415'],raw['tcp_pose']['T_base_tcp'])
            fresh=True
        e=self.latest
        if not e or e.number!=old.number or e.sid!=s.snap or e.at!=s.d.time:
            raise RuntimeError('wrong live exposure')
        s.current(e.sid)
        proposal=dict(args,snapshot_id=e.sid)
        basis=dict(previous=old.sid,previous_s=old.at,current=e.sid,current_s=e.at,
                   operation=e.number,controller_photo=True)
        reason=metric=None
        if write:
            try:
                src=prior(s.ops,s.stages,s.d.time)
                metric=recheck(old,e,[args['x_m'],args['y_m']],src,s.region)
                if metric['changed']:reason='landing_changed_while_waiting'
            except (ArithmeticError,ValueError,IndexError,KeyError,TypeError) as exc:
                reason='read_unavailable_'+type(exc).__name__
        c.emit('photo_rechecked',cid=key,tool=name,basis=basis,new_exposure=fresh,
               proposed=proposal,change=metric,refusal=reason,elapsed_ns=monotonic_ns()-at)
        if reason:
            return dict(status='not_started',error=reason,executed=False,dispatched=False,
                        remeasurement=basis,advice='Observe the current scene and decide again.')
        if write:
            x=c.active
            if (not x or x['cid']!=key or x['tool']!=name or x['start_s']!=e.at or
                    not exact(x['args'],args) or x['operation']!=old.number+1):
                raise RuntimeError('unbound place instruction')
            x.update(requested=args,args=proposal,remeasurement=basis)
        result=call(s,name,proposal,events)
        return dict(result,remeasurement=basis)
