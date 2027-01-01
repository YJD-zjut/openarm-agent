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
