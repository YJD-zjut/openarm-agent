"""Translate existing placement geometry to a *necessary*, not sufficient, condition.

No actions, independent IK, hidden state, object coordinates or choice of XY.
"""
from math import isfinite
from rua_r06m.relative_placement import relative_placement
from rua_r08m.chain_scope import describe


def explain(g):
    if not isinstance(g,dict):
        return
    # This is the numerical part of an old read-only R06 geometry query.
    rel=relative_placement({'geometry':g, 'executed':False}).get('relative_geometry')
    if rel is None:
        return
    try:
        w=g['wrist_axis_point_in_tcp']
        if len(w)!=3 or not all(type(a) in (float,int) and isfinite(a) for a in w):
            return
        high,low=[describe(g,t) for t in g['high_low_min_wrist_distance']]
    except (KeyError,TypeError,ValueError,OverflowError):
        return
    return dict(shoulder_base_xy_m=g['shoulder_axis_point'][:2],
                requested_delta_from_tcp_m=rel['base_xy_from_current_tcp_m'],
                carry=high,lower=low,
                scope='Requested XY, fixed tilt, Base Z yaw. Current local placement family only. '
                      'Outside even with tolerance: wrist exceeds chain bound. '
                      'Inside does not prove IK, clear path, support or actual release.')


class Reach:
    """Same action set and writer; deliver geometry only where it already exists."""
    def descriptor(self,sim):
        return lambda value: dict(relative_geometry=explain(value.get('geometry')))

    def call(self,s,name,args,events):
        v=super().call(s,name,args,events)
        if name=='check_placement' and v.get('executed') is False:
            g=v.get('geometry')
        elif (name=='place_on_support' and v.get('reason')=='bounded_transport_search_failed'
              and v.get('partial') is False and v.get('halted') is False
              and not v.get('execution_unknown')):
            g=v.get('placement_geometry')
        else:
            return v
        detail=explain(g)
        return dict(placement_bound=detail,**v) if detail else v
