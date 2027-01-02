"""Optional visual alignment on an authorized, open-handed approach only.

The environment and the tracker have different inputs. No contact, simulator
identifier, external forces, object position or class enters the optical path.
"""
from hashlib import sha256
from io import BytesIO
from time import monotonic_ns
import numpy as np
from PIL import Image

from model import axes,pose
from plan import fk
from rua_r08m.foundation.retime import produce
from rua_r08m.foundation.signals import exposure,check_source
from .arm_cell import ArmCell
from .steering import SteeredApproach,SteeredCell
from .target_track import ASSOCIATION_M,SurfaceServo
from .upstream.steering import SteeringChannel


from .fixtures import TRACKING as FIXTURES,RECENTER,PAIRS


def pixels(run,key):
    folder,src=check_source(run,key)
    rgb=(folder/'d415.png').read_bytes()
    packet=(folder/'d415.npz').read_bytes()
    hashes=src['views']['d415']
    if (sha256(rgb).hexdigest()!=hashes['png_sha256'] or
            sha256(packet).hexdigest()!=hashes['packet_sha256']):
        raise ValueError('optical_evidence_changed')
    with np.load(BytesIO(packet),allow_pickle=False) as g:
        from .packet import depth
        return (np.asarray(Image.open(BytesIO(rgb))),depth(g),g['T_base_camera']),src


class FollowingCell(SteeredCell):
    def progress(self):
        # No user-message fixture. A visual change can only appear in its
        # operation's actual receipt and the associated historical imagery.
        ArmCell.progress(self)
        s,x=self.sim,self.active
        sensor=getattr(s,'sensor',None)
        if not (sensor and x and s.ops and s.ops[-1]['operation_number']==x['operation']
                and s.stages and s.stages[-1]['label']=='approach'
                and not sensor.channel.has_pending() and not s.locked):
            return
        t=float(s.d.time)
        if t+1e-10<x.get('next_servo',x['start_s']+self.timeline.period):
            return
        x['next_servo']=t+self.timeline.period
        before=monotonic_ns()
        if self.samples and abs(self.samples[-1]['sim_s']-t)<1e-7:
            key=self.samples[-1]['evidence_id']
            shared=True
        else:
            # This is part of the selected tool, not a side-model request.
            meta,_=exposure(s,x['cid'],x['attempt'],'approach',cameras=('d415',))
            key=meta['public']['evidence_id']
            shared=False
        frame,meta=pixels(s.run,key)
        pub=meta['public']
        if (pub['attempt_id']!=x['attempt'] or pub['operation']!=x['operation']
                or meta['call_id']!=x['cid'] or abs(pub['sim_s']-t)>1e-7):
            raise ValueError('optical_binding')
        obs=sensor.observe(frame,key,pub['sim_s'])
        s.optical.append(obs)
        self.emit('surface_sample',turn=x['turn'],cid=x['cid'],attempt=x['attempt'],
                  shared=shared,read_ns=before,sampled_ns=meta['sampled_ns'],
                  ready_ns=meta['published_ns'],sample=obs)


class FollowingArm(SteeredApproach):
    short_brake=True
    sensor=None
    recenter=False

    def dispatch(self,tool,**args):
        if tool!='execute_grasp_attempt':
            return super().dispatch(tool,**args)
        original=args.copy()
        enabled=args.pop('track_target',True)
        if type(enabled)!=bool:
            return dict(dispatched=False,error='track_target_boolean')
        ref=self.previews.get(args.get('preview_id'))
        self.optical=[]
        self.rebinding=None
        self.correction=None
        self.reframing=None
        try:
            if enabled and ref and ref[0]==self.snap and ref[1]=='d415':
                sid,cam,j=ref
                sensor=SurfaceServo(self.frames[cam],sid,j,self.views[cam][j],self.members[cam][j],
                                    SteeringChannel() if self.shadow else self.steering,rapid=self.recenter)
                self.sensor=sensor
            value=super().dispatch(tool,**args)
            if value.get('attempt_id') and self.ops and self.ops[-1]['attempt_id']==value['attempt_id']:
                op=self.ops[-1]
                op['intent']=original
                op['visual_servo']=dict(enabled=enabled,active=self.sensor is not None,
                        shadow=self.shadow,samples=len(self.optical),hypothesis=self.rebinding,
                        correction=self.correction)
                if self.recenter:
                    op["visual_servo"]["reframing"]=self.reframing
                remember=getattr(self,'remember_interruption',None)
                if remember and self.sensor and value.get('reason')=='visual_target_changed':
                    remember(self.sensor,op)
            return value
        finally:
            self.sensor=None

    def tracked_grasp_center(self,center):
        if not self.sensor or self.shadow or not self.sensor.proposal:
            return center
        sensor=self.sensor
        if (self.locked or self.planner.payload is not None or self.planner.allowed is not None
                or self.snap!=sensor.source or self.focus!=sensor.item or
                sensor.channel.has_pending() or not self.optical or
                sensor.proposal['at_s']>self.d.time):
            raise ValueError('stale_surface_reference')
        v=sensor.proposal['item']
        xyz=np.array(v['top'])
        delta=xyz-sensor.initial
        self.rebinding=dict(source=sensor.source,index=sensor.index,
            evidence_id=sensor.proposal['frame'],at_s=sensor.proposal['at_s'],
            previous_top=sensor.initial.tolist(),observed_top=xyz.tolist(),
            observed_delta_mm=(delta*1000).tolist())
        self.control_event('surface_hypothesis',attempt=self.ops[-1]['attempt_id'],**self.rebinding)
        self.focus=v
        # No new motion here. General.inspect_scene and Bound's original
        # same-object verification must both use the fresh wrist observation.
        return center+delta

    def segment_progress(self,label,n):
        if label=='reframe':
            if self.m.opt.timestep!=.001:
                raise ValueError('simulation_tick')
            return produce(n)
        return super().segment_progress(label,n)

    def reframe_wrist(self,sid):
        """One measured translation, same open grip and TCP orientation.

        PyRUA-Lean hooks.py smooth_drift target + delta, adapted to a
        settled, independently checked joint segment. Only a cropped wrist
        observation consistent with that delta can request another look.
        """
        if (not self.recenter or self.shadow or not self.sensor or not self.rebinding
                or self.reframing is not None):
            return False
        self.current(sid)
        proposal=self.sensor.proposal
        if (not self.active or self.active[1] is not None or self.locked or
                self.planner.allowed is not None or self.planner.payload is not None or
                self.d.ctrl[15]!=self.m.actuator_ctrlrange[15,1] or
                self.sensor.channel.has_pending() or not proposal or
                self.focus!=proposal['item'] or proposal['frame']!=self.rebinding['evidence_id']):
            raise ValueError('invalid_reframe_state')
        # Same geometric test as general09.Body.inspect_scene, without
        # treating a cropped view as a valid match for descent.
        v=self.focus
        near=[k for k,w in enumerate(self.views['d435'])
              if np.linalg.norm(np.subtract(w['top'],v['top']))<ASSOCIATION_M
              and np.max(abs(np.sort(w['span'])-np.sort(v['span'])))<ASSOCIATION_M]
        if len(near)!=1 or not self.views['d435'][near[0]]['edge']:
            return False
        start=fk(self.d).copy()
        goal=start.copy()
        goal[:3,3]+=np.subtract(v['top'],self.sensor.initial)

        def margin(tcp):
            uv=self.projection(v,tcp)
            return float(min(uv.min(),([640,480]-uv).min()))

        old,new=margin(start),margin(goal)
        self.reframing=dict(snapshot=sid,cropped_index=near[0],from_px=old,to_px=new,
                            desired_tcp=goal.tolist(),at_s=float(self.d.time))
        if not (np.isfinite([old,new]).all() and new>max(old,2.)):
            return False
        q=self.planner.ik(goal,self.d.qpos[9:16].copy())
        if q is None:
            self.reframing['rejected']='ik'
            return False
        self.current(sid)
        self.control_event('surface_reframe',attempt=self.ops[-1]['attempt_id'],**self.reframing)
        self.move(q,self.d.ctrl[15],'reframe')
        self.reframing['end_s']=float(self.d.time)
        return True

    def tracked_lift(self,u,q2,goal,sid):
        if not self.rebinding:
            return u
        return self.aligned_lift(u,q2,goal,sid)

    def aligned_lift(self,u,q2,goal,sid):
        if self.snap!=sid or self.locked or self.planner.payload is not None or self.planner.allowed is not None:
            raise ValueError('invalid_correction_state')
        # Original 81 mm lift height at the fresh, measured descent centre.
        above=pose(goal[:3,3]+axes[:,2]*.081,goal[:3,:3])
        new=self.planner.ik(above,u)
        if new is None:
            raise ValueError('shifted_lift_ik')
        if self.planner.check(self.d,[self.d.qpos[9:16],q2,new]):
            raise ValueError('shifted_grasp_sweep')
        self.correction=dict(wrist_snapshot=sid,descent_tcp=goal[:3,3].tolist(),
                             observed_above=above[:3,3].tolist())
        self.control_event('surface_alignment',attempt=self.ops[-1]['attempt_id'],**self.correction)
        return new


def bind(build,fixture):
    from .impulse import body
    class Body(FollowingArm,build.sim_class):
        shadow=fixture=='shadow'
        recenter=fixture in RECENTER
    base=Body
    if fixture in ('recover_pair','framed_pair'):
        from .recovery import WristRecovery
        class Recovered(WristRecovery,Body):
            fit_all=fixture=='framed_pair'
        base=Recovered
    if fixture in PAIRS:
        from .release_contact import ContactReview
        from .retreat import HandExit
        class WithRetreat(HandExit,ContactReview,Body):
            pass
        base=WithRetreat
    class Pilot(build):
        sim_class=body(base,FIXTURES[fixture])
        runtime_class=FollowingCell

        def setup(self):
            context=super().setup()
            method,=[t['function'] for t in self.methods if t['function']['name']=='execute_grasp_attempt']
            method['parameters']['properties']['track_target']=dict(type='boolean',
                description='默认允许在接近中用 D415 跟踪所选表面，false 关闭。为工具内部视觉，与额外运动反馈开关独立。'
                            '可用时会尝试局部校正或因目标失效提前停下，仍须腕部复核。')
            return context

        def call(self,s,name,args,events):
            value=super().call(s,name,args,events)
            if (name=='execute_grasp_attempt' and value.get('attempt_id') and s.ops and
                    value['attempt_id']==s.ops[-1]['attempt_id'] and not s.shadow and s.optical):
                last=s.optical[-1]
                value=dict(value,surface_tracking=dict(camera='d415',samples=len(s.optical),
                       last=dict(status=last['status'],evidence_id=last['evidence_id'],sim_s=last['sim_s']),
                       hypothesis=s.rebinding,alignment=s.correction,historical=True))
                if s.reframing:
                    notice=s.reframing
                    value['surface_tracking']['wrist_review']=dict(
                        cropped_snapshot=notice['snapshot'],completed='end_s' in notice)
            return value
    return Pilot
