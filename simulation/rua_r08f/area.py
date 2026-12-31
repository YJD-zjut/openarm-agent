"""Local OpenArm opt-in: a sparse map of the *body*, not the scene.

The same transport08 IK, yaw family and sweep as the native interface. Use
only the right-arm encoder, one symmetric slider, known left parking reference
and installation. Never read object geometry, contacts, planner payload,
object ID, an experiment goal or a prior point. Never issue a plan or action.
"""
from collections import Counter
from functools import lru_cache
from math import isfinite
from scipy.stats import qmc
import numpy as np
from model import table, axes, half
from plan import mj, fk, Planner
from transport08 import routes
from rua_r08m.free_sweep import default_body


# Body-only sampling cost and message size, not a bound on XY or actor tools.
EXPONENT=4


def sample_points():
    uv=(qmc.Sobol(2,scramble=False).random_base2(EXPONENT)*2-1)*half[:2]
    center=table+axes[:,2]*half[2]
    # Test the same millimetre-grid proposals we publish. Exact action XY
    # remains unrestricted. Omit points on the desk boundary in this sample.
    xyz=center+uv@axes[:,:2].T
    return np.round(xyz[~np.any(np.abs(uv)>=half[:2],axis=1),:2],3)


def sweep(right, upper, lower, points):
    q=np.asarray(right,dtype=float)
    if (q.shape!=(8,) or not np.isfinite(q).all() or not isfinite(upper)
            or not isfinite(lower) or not 0<lower<=upper):
        raise ValueError('invalid joint or same-plane measurements')
    m=default_body()
    d=mj.MjData(m)
    # Initial parked arm from backend.Sim. Not the unobserved left slider.
    d.qpos[:9]=[0.,0.,0.,1.57,0.,0.,0.,.044,.044]
    d.qpos[9:17]=q
    d.qpos[17]=q[-1]
    mj.mj_fwdPosition(m,d)
    t=fk(d)
    if np.dot(t[:3,2],axes[:,2])>-.999:
        raise ValueError('outside native vertical placement family')
    center=table+axes[:,2]*half[2]
    p=Planner(m)
    hits=[]
    misses=Counter()
    for xy in points:
        z=center[2]-axes[:2,2]@(xy-center[:2])/axes[2,2]
        local=axes.T@(np.r_[xy,z]-table)
        edge=1000*np.min(half[:2]-np.abs(local[:2]))
        if edge<=0:
            misses['outside']=misses.get('outside',0)+1
            continue
        log=[]
        ok=routes(m,d,t[:3,:3],xy,z,q[:7].copy(),p,log,upper,
                  lower_tcp_above_table=lower)
        if ok is not None:
            hits.append([*map(float,xy),round(edge)])
        else:
            misses[Counter(x['result'] for x in log).most_common(1)[0][0]]+=1
    return dict(checked=len(points),base_xy_m_and_nearest_edge_mm=hits,
                misses_by_most_frequent_stage=dict(misses))


@lru_cache(maxsize=8)
def _bank(q,upper,lower):
    return sweep(q,upper,lower,sample_points())


def envelope(right,geometry):
    """Height references are from the existing public placement geometry."""
    g=geometry
    center=table+axes[:,2]*half[2]
    xy=np.asarray(g['requested_xy'])
    z=center[2]-axes[:2,2]@(xy-center[:2])/axes[2,2]
    upper=g['height_parameter_m']
    lower=g['high_low_tcp_z'][1]-z
    if abs(upper-lower)<1e-12:
        lower=upper
    sample=_bank(tuple(map(float,right)),float(upper),float(lower))
    return dict(**sample,executed=False,dispatch_authorization=None,
        scope='Base [x m,y m,nearest edge mm]. Sparse body-only nominal IK and desk/arm sweep. '
              'Parked left arm, symmetric slider. Omits load and all objects. Neither empty space '
              'nor permission. Other XY remain possible. Actual dispatch independently checked.')


class BodyHints:
    """Augment the actual failed query, never relabel a failure or substitute XY."""
    batch=False

    def call(self,s,name,args,events):
        v=super().call(s,name,args,events)
        denied=(name=='place_on_support' and v.get('reason')=='bounded_transport_search_failed'
                and v.get('partial') is False and v.get('halted') is False
                and not v.get('execution_unknown'))
        dry=(name=='check_placement' and v.get('executed') is False
             and v.get('nominal_route_found') is False)
        # Multi-point probes used to omit the same evidence. Do not conflate
        # a stale, partial or malformed query with a geometric miss.
        many=(self.batch and name=='placement_probes' and v.get('executed') is False
              and not v.get('error') and v.get('snapshot_id')==args.get('snapshot_id')==s.snap
              and v.get('operation_number')==len(s.ops)
              and v.get('rows') and len(v['rows'])==len(args['points'])
              and all(r.get('nominal_clear') is False and not r.get('error') for r in v['rows']))
        if (not (dry or denied or many) or s.locked or v.get('execution_unknown')
                or v.get('halted') or v.get('partial')):
            return v
        geometry=v.get('geometry' if dry else 'placement_geometry')
        if not geometry and not many:
            return v
        # Only the same once-public encoder projection as get_robot_state.
        # A separate scratch body cannot consume a live plan or camera token.
        from rua_r08m.foundation.signals import observable
        from copy import deepcopy
        try:
            if many:
                # Same computation as check_placement. The first XY supplies
                # only the local calibration origin, never a suggested target.
                from rua_r05m.placement_preview import point_scope
                geometry=point_scope(s,*v['rows'][0]['base_xy_m'])[0]
            right=observable(s.get_robot_state())['joint_state']['position']
            info=deepcopy(envelope(right,geometry))
        except (ArithmeticError,RuntimeError,TypeError,KeyError,ValueError,IndexError) as e:
            info=dict(unavailable=type(e).__name__)
        return dict(v,body_only_samples=info)
