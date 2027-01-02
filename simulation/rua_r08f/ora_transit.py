"""Opt-in, measured level transfers and guarded descent comparisons in the isolated R08-F Panda worker.

Controller binding adapted from Fast-RUA/ORA's planned_motion._osc_line_reference
and local_motion; see upstream/ora/README.md. No joint planner or collision
certificate. Only the body worker owns its step, contact checks and brake.
"""
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from .upstream.ora import libero_osc,osc_transit

PROFILE=Path(__file__).parent/'upstream/ora/motion-profile-v4.json'


def section():
    return osc_transit.validate_osc_transit(json.loads(PROFILE.read_bytes())['osc_transit'])


def applies(cmd,action,facts,state,pulse):
    # This transfer has no planned surface contact. Never turn a vertical,
    # monitored, preview-bound joint or explicit support command into it.
    return (action=='carry' and not pulse and facts.get('empty') is False and
            facts.get('opposed_recent') is True and facts.get('supported') is False and
            set(cmd)=={'xyz','quat'} and cmd['xyz'][2]==float(state['eef'][2]) and
            list(cmd['xyz'][:2])!=list(state['eef'][:2]) and
            osc_transit.rotation_angle(state['quat'],cmd['quat'])<=section()['max_rotation_rad'])


def scale_contract(ctrl):
    cfg={k:np.asarray(getattr(ctrl,k),dtype=float).tolist() for k in
         ('input_min','input_max','output_min','output_max')}
    return cfg,libero_osc.libero_osc_action_contract(dict(cfg,control_delta=ctrl.use_delta))


def jaw_hold(ctrl,state,step,updates,base,surface,upper):
    """Adapt LIBERO local_motion._step_local_command for a stationary set_gripper.

    Keep the real arm updates, finger drive and original independent guard.
    No force, hidden object state, or inference that a command has completed.
    """
    from limits13 import check
    _,contract=scale_contract(ctrl)
    first=state()
    target=np.array(first['eef'],copy=True)
    check(target,base,surface,upper=upper)
    goal=Rotation.from_quat(first['quat'])
    for _ in range(updates):
        x=state()
        d=np.clip(target-x['eef'],-.025,.025)
        w=np.clip((goal*Rotation.from_quat(x['quat']).inv()).as_rotvec(),-.10,.10)
        u=libero_osc.inverse_controller_scale(np.r_[d,w],contract)
        step(np.r_[np.clip(u[:3],-.53,.53),np.clip(u[3:],-.35,.35),-1.])


class Transfer:
    def __init__(self,ctrl,start,cmd,tick,*,descent=False):
        self.limit=.53
        if descent:
            # Inherit the native paced-lowering cap. Never substitute the
            # airborne speed or relax the support monitor or end criteria.
            from r03d_support import pace
            if (set(cmd)!={'xyz','quat','until_support'} or cmd['until_support'] is not True
                    or not cmd['xyz'][2]<start['eef'][2]):
                raise ValueError('not a guarded descent')
            self.limit=float(pace(np.ones(3))[0])
        # Bind the live RoboSuite contract rather than assuming delta units.
        cfg,self.contract=scale_contract(ctrl)
        p=section()
        kp=np.asarray(ctrl.kp)
        if (not np.allclose(kp,p['osc_kp']) or not np.allclose(ctrl.kd,2*np.sqrt(kp))
                or not np.isclose(tick,.05)):
            raise ValueError('unexpected Panda servo profile')
        self.goal=[*cmd['xyz'],*cmd['quat']]
        # Keep the previous worker command maxima (.53/.35). Scale back
        # planned rates when the lead would reach past those maxima.
        limit=np.minimum(-np.array(cfg['output_min']),cfg['output_max'])
        lead=osc_transit.lead_s(p)
        v=min(p['follow_speed_m_s'],float(min(limit[:3]))*self.limit/lead)
        w=min(p['follow_angular_rad_s'],float(min(limit[3:]))*.35/lead)
        self.reference=osc_transit.straight_line_reference(
            [*start['eef'],*start['quat']],self.goal,linear_m_s=v,angular_rad_s=w,
            linear_accel_m_s2=p['accel_m_s2'],angular_accel_rad_s2=p['angular_accel_rad_s2'],
            tick_s=tick,lead_s=lead)
        self.binding=dict(linear_m_s=v,angular_rad_s=w,tick=tick,lead_s=lead,
            kp=float(kp[0]),output_max=cfg['output_max'],total=self.reference['ticks'],
            target=self.goal,scope='level airborne OSC reference only; original guard and 54 step window')

        if descent:
            self.binding.update(translation_limit=self.limit,
                                scope='paced support approach; original guard and 54 step window')

    def at(self,j,state):
        aims=self.reference['aims']
        aim=aims[j] if j<len(aims) else self.goal
        d=np.r_[np.asarray(aim[:3])-state['eef'],
                (Rotation.from_quat(aim[3:])*Rotation.from_quat(state['quat']).inv()).as_rotvec()]
        u=libero_osc.inverse_controller_scale(d,self.contract).astype(float)
        for v,cap in ((u[:3],self.limit),(u[3:],.35)):
            # Common scaling keeps the direction at the local command bound.
            v*=cap/max(cap,float(np.max(np.abs(v))))
        return u
