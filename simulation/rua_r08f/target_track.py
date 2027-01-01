"""Table-frame adapter for PyRUA-Lean. Inputs are public RGB-D and calibration only."""
from time import monotonic_ns
import numpy as np
from model import axes,table,half,K
from .upstream.frame_diff import VisualTargetTracker


def table_optics(T):
    # Local optical z points forward. PyRUA expects OpenGL. Express XYZ in
    # the calibrated support frame, so a sloping desk really is planar.
    k=K['d415']
    intr=np.array([[k['fx'],0.,k['ppx']-.5],[0.,k['fy'],k['ppy']-.5],[0.,0.,1.]])
    ext=np.eye(4)
    ext[:3,:3]=axes.T@T[:3,:3]@np.diag([1.,-1.,-1.])
    ext[:3,3]=axes.T@(T[:3,3]-table)
    return intr,ext


class PatchTrack:
    """One caller-selected visible patch. No implicit re-identification or world labels."""
    def __init__(self,frame,source,index,item,members):
        rgb,z,T=frame
        self.source=source
        self.index=index
        self.T=T.copy()
        self.K,self.E=table_optics(T)
        self.initial=np.asarray(item['top'])
        self.xyz=tuple(axes.T@(self.initial-table))
        mask=np.zeros(z.shape,dtype=bool)
        mask[members]=True
        if item['edge'] or int(mask.sum())!=item['pixels']:
            raise ValueError('incomplete_anchor')
        self.tracker=VisualTargetTracker(enable_velocity_lead=False)
        self.tracker.register(prompt=str(index),camera='cam_head',center_xyz=self.xyz,
                 top_z=self.xyz[2],centroid_rc=None,box_px=None,color_rgb=rgb,
                 mask=mask,depth_m=z,intrinsic=self.K,extrinsic=self.E,step=0)
        self.anchor=self.tracker.match_target(self.xyz,current_step=0)
        if self.anchor is None:
            raise ValueError('missing_anchor')

    def observe(self,frame,sid,at):
        start=monotonic_ns()
        rgb,z,T=frame
        if not np.allclose(self.T,T,atol=1e-10,rtol=0):
            raise ValueError('camera_moved')
        obs=self.tracker.track(self.anchor,rgb,z,self.K,self.E,table_z=float(half[2]))
        out=dict(anchor=self.source,index=self.index,evidence_id=sid,sim_s=float(at),
                 status=obs.status,confidence=float(obs.confidence),shift_m=float(obs.shift_m))
        if obs.new_xyz is not None:
            top=table+axes@np.array(obs.new_xyz)
            out.update(top=top.tolist(),delta_mm=(1000*(top-self.initial)).tolist())
        out['tracker_ms']=(monotonic_ns()-start)/1e6
        return out


# Same metric used for the original wrist/surface association. A stale view
# cannot expand this tolerance. It can only trigger new measurement.
ASSOCIATION_M=.009


def compatible(source,v,anchor):
    """Visible support, scale and appearance. No label or renderer identity."""
    return (not v['edge'] and abs(v['height']-source['height'])<ASSOCIATION_M
            and np.max(abs(np.sort(v['span'])-np.sort(source['span'])))<ASSOCIATION_M
            and np.all(abs(np.subtract(v['rgb'],source['rgb']))<=anchor.color_std))


class SurfaceServo(PatchTrack):
    def __init__(self,frame,source,index,item,members,channel,*,rapid=False):
        from .upstream.steering import DuplexController
        super().__init__(frame,source,index,item,members)
        self.rapid=rapid
        self.item=item
        self.mask=np.zeros(frame[1].shape,dtype=bool)
        self.mask[members]=True
        self.seed_depth=frame[1][members].copy()
        self.tracker.smooth_min_m=ASSOCIATION_M
        self.controller=DuplexController(steering=channel,tracker=self.tracker,table_z=float(half[2]))
        self.channel=channel
        self.last=None
        self.proposal=None

    def visible(self,v):
        """The new centre must project inside the original measured footprint."""
        q=self.tracker.project_world_to_pixel(axes.T@(np.array(v['top'])-table),self.K,self.E)
        if q is None:
            return False
        r,c=map(round,q[:2])
        h,w=self.mask.shape
        return bool(0<=r<h and 0<=c<w and self.mask[r,c])

    def observe(self,frame,sid,at):
        from general09 import patches
        from .upstream.frame_diff import TrackUpdate
        from .upstream.steering import TurnPreempted
        start=monotonic_ns()
        rgb,z,T=frame
        if not np.allclose(self.T,T,atol=1e-10,rtol=0) or z.shape!=self.mask.shape:
            raise ValueError('calibration_changed')
        if self.last and not at>self.last['sim_s']:
            raise ValueError('noncausal_frame')
        depths=z[self.mask]
        valid=np.isfinite(depths)&(depths>0)
        dz=depths-self.seed_depth
        farther=int(np.count_nonzero(valid&(dz>ASSOCIATION_M)))
        unavailable=int(np.count_nonzero(~valid))
        nearer=int(np.count_nonzero(valid&(dz<-ASSOCIATION_M)))
        out=dict(anchor=self.source,index=self.index,evidence_id=sid,sim_s=float(at),
                 rays=len(depths),farther=farther,nearer=nearer,invalid=unavailable)
        hit=None

        def check(raw):
            nonlocal hit
            out.update(raw=raw.status,raw_confidence=float(raw.confidence))
            # Foreground robot pixels only shorten rays. A raw static
            # response can conceal a partly vacated long, uniform patch.
            if not farther and raw.status=='static' and self.proposal is None:
                return raw
            found=[v for v in patches(frame,'d415') if compatible(self.item,v,self.anchor)]
            out['compatible']=len(found)
            if len(found)==1:
                v=found[0]
                delta=np.subtract(v['top'],self.initial)
                out.update(measured_top=v['top'],measured_mm=(delta*1000).tolist())
                if self.visible(v):
                    hit=v
                    return TrackUpdate('recheck',prompt=self.anchor.prompt)
                if farther>len(depths)/2:
                    return TrackUpdate('large_jump',prompt=self.anchor.prompt,new_xyz=tuple(
                        axes.T@(np.array(v['top'])-table)),shift_m=float(np.linalg.norm(delta)))
            # A few nearer rays cannot hide evidence from a majority of the
            # *original* area. Still require the upstream disappearance verdict
            # in a mixed view. Missing and nearer rays never vote for vacancy.
            if farther>len(depths)/2 and (not nearer or (self.rapid and raw.status=='vanished')):
                return TrackUpdate('vanished',prompt=self.anchor.prompt)
            # Neither a partial match nor a closer occluder constitutes a
            # displacement vector. No new destination is inferred.
            return TrackUpdate('occluded',prompt=self.anchor.prompt)

        def reacquire(prompt):
            if hit is None or prompt!=self.anchor.prompt:
                return None
            return dict(found=True,center_xyz=tuple(axes.T@(np.array(hit['top'])-table)))

        try:
            u=self.controller.check_visual_servo(self.anchor,rgb,z,self.K,self.E,
                  surface_check_fn=check,reacquire_fn=reacquire,
                  max_reacquire_shift_m=float(np.linalg.norm(self.item['span'])))
        except TurnPreempted as exc:
            # Synchronous conversion at the sensor boundary. The channel is
            # still pending for the only writer; never unwind a physical step.
            if exc.event is not self.channel.peek() or exc.event.kind!='target_moved':
                raise
            self.proposal=None
            out.update(status='invalidated',reason=exc.event.data['reason'])
        else:
            if u.reacquired_via_sam3:
                raise RuntimeError('unavailable perception service')
            out['status']=u.status
            if hit is not None:
                if u.status=='smooth_drift':
                    self.proposal=dict(item=hit,frame=sid,at_s=at)
                elif u.status=='static':
                    self.proposal=None
        out['tracker_ms']=(monotonic_ns()-start)/1e6
        self.last=out
        return out
