"""Visible relative motion evidence for OpenArm. Sim-only, never dispatch."""
from pathlib import Path
import json
import numpy as np

from plan import Planner
from .e2 import Paced
from .episode import main
from .free_sweep import default_body, predict


def forecast(sim, args, result):
    sid=args['snapshot_id']
    sim.current(sid)
    if sim.planner.payload or sim.planner.allowed or sim.locked:
        raise ValueError('unloaded_fresh_reference_only')
    if any(sim.cfg.get(k) for k in ('barrier11','latency_steps','depth_noise','drop','mask')):
        raise ValueError('installation_not_verified')
    if any(k in sim.cfg for k in ('gain','torque_scale','mass_scale','damping','friction',
                                  'pad_mu','velocity_gain','gravcomp')):
        raise ValueError('default_actuation_only')
    model=default_body()
    q=sim.d.qpos[:18].copy()
    v=sim.d.qvel[:18].copy()
    u=sim.d.ctrl.copy()
    if int(sim.m.nu)!=model.nu or sim.m.opt.timestep!=model.opt.timestep:
        raise ValueError('body_signature')
    # The original Kinematic Planner already accepted the request. Rebuild
    # the goal using the reported TCP on a separate body-only scratch model.
    goal=Planner(model).ik(np.asarray(result['goal_tcp']), q[9:16])
    if goal is None:
        raise ValueError('free_body_ik_failed')
    views=[sim.cameras_by_id[sid,c] for c in sim.frames]
    for obs in views:
        identity=obs.identity
        if not (identity.state_id==identity.snapshot_id==sid and
                identity.time_s==float(sim.d.time) and identity.frame=='base' and
                identity.camera in ('d415','d435')):
            raise ValueError('sensor_identity_changed')
    data=predict(q,v,u,goal,views)
    sim.current(sid)
    if not (np.array_equal(u,sim.d.ctrl) and np.array_equal(v,sim.d.qvel[:18])):
        raise ValueError('dynamics_state_changed')
    data['joint_target_rad']=goal.tolist()
    return data


class Predicted(Paced):
    """Keep original wire, permission and action set until a check is requested."""
    def call(self, sim, name, args, events):
        result=super().call(sim,name,args,events)
        if name!='check_motion' or not result.get('feasible'):
            return result
        try:
            response=forecast(sim,args,result)
        except Exception as exc:
            # Only the optional read failed. Preserve the exact native planner
            # answer and never create an action or an apparent collision verdict.
            response=dict(unavailable=type(exc).__name__,
                          detail=str(exc)[:120] if type(exc) is ValueError else None,
                          dispatch_authorization=None,executed=False)
        return dict(result,unloaded_palm_prediction=response)


if __name__=='__main__':
    main(Predicted)
