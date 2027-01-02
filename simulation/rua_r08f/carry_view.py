"""Panda observation binding for the unmodified ORA depth-world modules.

Only depth, calibration, current measured arm state and the pinned robot
model are used. Load spheres describe seen surfaces. No clearance certificate.
"""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from .free_osc import robot,visible
from .upstream.ora import depth_world as dw,depth_world_inputs as wi,paths,path_clearance


def line_samples(start,goal):
    segment=paths.line(start,goal)
    return [segment.pose(t) for t in paths.line_grid(segment)]


def hand_masks(robot_state,packet):
    """Same ray/edge convention as the existing Panda pixel_clouds."""
    from r01_b2 import rays,kinds,maximum_filter
    cams=[]
    for native,local in zip(wi.CAMERAS,('agentview','robot0_eye_in_hand'),strict=True):
        z,k,t=(packet[local+i] for i in ('_z','_K','_T'))
        own=rays(robot_state,packet,local,.5)
        use=(kinds(z,own,.003)=='occupied') & (z < -maximum_filter(
            np.where(own>0,-own,-np.inf),size=3)-.003)
        depth=np.where(use,z,0.)
        # Local pixel centre is index + .5, ORA uses index.
        calib=np.asarray(k,dtype=float).copy()
        calib[:2,2]-=.5
        cams.append(wi.DepthCamera(native,depth,calib,t,(0.,dw.PUBLIC_DEPTH_VOXEL_V1.max_depth_m)))
    return tuple(cams)


def transform(d,name):
    return np.r_[d.body(name).xpos,Rotation.from_matrix(
                 d.body(name).xmat.reshape(3,3)).as_quat()]


class LoadView:
    def __init__(self,raw,data,*,closed):
        if closed is not True:
            raise ValueError('no confirmed held load')
        p=visible(data)
        s=robot(raw,np.r_[p['arm_q'],p['jaw']])
        self.start=np.r_[p['eef'],p['quat']].tolist()
        # The hand *body* axes are the orientation convention in this actor,
        # the position is gripper0_grip_site. Do not use site axes as the hand.
        body=transform(s.d,'robot0_right_hand')
        site=s.d.site('gripper0_grip_site')
        self.offset=wi.pose_matrix(body)
        self.offset[:3,3]-=site.xpos
        self.offset=np.linalg.inv(wi.pose_matrix(np.r_[np.zeros(3),body[3:]]))@self.offset
        self.site_to_hand=site.xmat.reshape(3,3).T@wi.pose_matrix(body)[:3,:3]
        base=transform(s.d,'robot0_link0')
        self.world_to_base=np.linalg.inv(wi.pose_matrix(base))
        cameras=hand_masks(s,p)
        arrays={'base':base,'q':p['arm_q'],'jaw':p['jaw'],'directive':np.array(1.)}
        for v in cameras:
            for k in ('depth_m','intrinsic_cv','cam2world_cv','depth_range_m'):
                arrays[v.name+'_'+k]=getattr(v,k)
        inputs=wi.WorldInputs(wi._content_sha256(arrays),cameras,base,p['arm_q'],p['jaw'],1.)
        self.scene=dw.Scene(inputs,robot_spheres_base=[],start_hand_base=self.hand(self.start))
        self.source=dict(sha256=inputs.content_sha256,held=self.scene.holding,
            voxel_count=self.scene.held_voxels,spheres=len(self.scene.held_spheres_hand),
            hand_offset_m=self.offset[:3,3].tolist(),valid=self.scene.point_counts,
            fk_position_residual_mm=math.dist(p['eef'],site.xpos)*1000,
            fk_angle_residual_rad=float((Rotation.from_quat(p['quat'])*
                  Rotation.from_quat(body[3:]).inv()).magnitude()),
            gap_m=inputs.finger_gap_m)

    def hand(self,tcp):
        return self.world_to_base@wi.pose_matrix(tcp)@self.offset

    def evaluate(self,poses):
        s=self.scene
        if not s.holding or not len(s.held_spheres_hand):
            return dict(status='unknown',reason='no load spheres')
        rows=[s._held_base(self.hand(pose)) for pose in poses]
        if not rows or not np.isfinite(rows).all():
            raise ValueError('invalid load trajectory')
        param=s.parameters
        xyz=np.asarray(rows)[:,:,:3]
        rad=np.asarray(rows)[:,:,3:4]
        inside=bool(np.all(xyz-rad>=param.effective_low_m) and np.all(xyz+rad<param.effective_high_m))
        worst=path_clearance.path_clearance(rows,[path_clearance.HELD_LINK]*len(rows[0]),s.esdf,param)
        if not inside or worst['row'] is None:
            return dict(status='unknown',reason='incomplete grid',worst=worst)
        i=worst['row']
        support=s.support(self.hand(poses[i]))
        return dict(status='measured_depth_only',worst=worst,
              passes_upstream_tolerance=path_clearance.is_clear(worst),
              nearest=path_clearance.what_stands(worst,s,support),
              tcp=poses[i][:3],poses=len(poses))

    def segment(self,start,goal):
        return self.evaluate(line_samples(start,goal))
