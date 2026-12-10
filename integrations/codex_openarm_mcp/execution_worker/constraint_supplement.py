"""Optional task-constrained proposals; every output still needs full preparation."""
import time
import numpy as np
from scipy.optimize import least_squares
from planning.grasp_frames import contact_offset, face_alignment


def generate(rows, model, actual, wire, config, deadline):
    offset,_=contact_offset(config)
    if offset is None:return
    actual=np.asarray(actual);bias=np.asarray(wire)-actual
    reserve=np.deg2rad(2)
    lower=np.maximum(model.lower_bounds,model.lower_bounds-bias+reserve)
    upper=np.minimum(model.upper_bounds,model.upper_bounds-bias-reserve)
    if np.any(lower>=upper):return
    closing=np.asarray(config['closing_axis_tcp'])
    approach=np.asarray(config['approach_axis_tcp'])
    seen=set()
    for role,kind,surface,original in rows:
        target=np.asarray(original['key_tcp_poses']['grasp'])
        center=target[:3,3]+target[:3,:3]@offset
        axis=target[:3,:3]@closing
        key=(kind,tuple(np.round(center,7)),tuple(np.round(axis,7)))
        if key in seen:continue
        seen.add(key)
        for label,seed in [('actual',actual),('compensated_midpoint',(lower+upper)/2)]:
            if time.monotonic()>=deadline:return
            def residual(q):
                if time.monotonic()>=deadline:raise TimeoutError('search_budget_exhausted')
                tcp=model.forward(q)
                return np.r_[tcp[:3,3]+tcp[:3,:3]@offset-center,
                             .08*(tcp[:3,:3]@closing-axis)]
            try:
                fit=least_squares(residual,np.clip(seed,lower+1e-10,upper-1e-10),
                    bounds=(lower,upper),max_nfev=150)
            except TimeoutError:return
            error=residual(fit.x)
            if np.linalg.norm(error[:3])>.0001 or np.linalg.norm(error[3:])/.08>.0011:continue
            tcp=model.forward(fit.x);direction=tcp[:3,:3]@approach
            up=np.asarray(surface['normal_base'])
            if direction@up>=0:continue
            vertices=np.r_[np.asarray(surface['footprint_base_m']),
                           np.asarray(surface['footprint_base_m'])-config['object_height_m']*up]
            distance=float(np.max(np.abs((vertices-center)@direction)))+config['pregrasp_clearance_above_top_m']
            contacts={'pregrasp':center-direction*distance,'grasp':center,
                      'lift':center+config['lift_distance_m']*up}
            poses={}
            for stage,point in contacts.items():
                t=tcp.copy();t[:3,3]=point-tcp[:3,:3]@offset;poses[stage]=t.tolist()
            major=np.asarray(surface['major_axis_base']);minor=np.cross(up,major)
            width=float(np.ptp(vertices@(tcp[:3,:3]@closing)))
            candidate={**original,'key_tcp_poses':poses,
                'rotation_base_tcp':tcp[:3,:3].tolist(),'approach_axis_base':direction.tolist(),
                'contact_centers_base_m':{k:v.tolist() for k,v in contacts.items()},
                'approach_tilt_deg':float(np.rad2deg(np.arccos(np.clip(-up@direction,-1,1)))),
                'approach_azimuth_deg':float(np.rad2deg(np.arctan2(direction@minor,direction@major))%360),
                'tool_roll_deg':None,'object_width_m':width,'opening_check':'unknown',
                'jaw_clearance_per_side_m':None,'pregrasp_distance_m':distance,
                'face_alignment':face_alignment(tcp[:3,:3],surface,closing),
                'supplement_evidence':{'initialization':label,'initial_q':seed.tolist(),
                    'endpoint_q':fit.x.tolist(),'evaluations':fit.nfev,'residual':error.tolist(),
                    'physical_geometry_verified':False}}
            yield ('task_constraint_supplement',kind,surface,candidate)
