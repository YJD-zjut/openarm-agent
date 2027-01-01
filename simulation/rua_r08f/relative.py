"""Opt-in projection of unranked public reach results, never a policy.

Expose *both* absolute and relative frames. The body samples remain nominal.
No new probes, latch, material, success classifier, writer or authorizer.
"""
import numpy as np
from rua_r05m.placement_preview import geometry
from rua_r08m.chain_scope import at_pose


def annotate(public, g, *, route=False):
    xyz=np.array(g['current_tcp'],dtype=float)
    if xyz.shape!=(3,) or not np.isfinite(xyz).all():
        raise ValueError('invalid current tcp')
    if route:
        pose=np.asarray(public['goal_tcp_base_m'],dtype=float)
        if (pose.shape!=(4,4) or not np.isfinite(pose).all() or
                not np.allclose(pose[:3,3]-xyz,public['nominal_base_translation_m'],rtol=0,atol=1e-8)):
            raise ValueError('different endpoint')
        bound=at_pose(g,pose)
        if not np.isfinite(list(bound.values())).all():
            raise ValueError('indeterminate bound')
        return dict(public,endpoint_context=dict(
            tcp_base_m=xyz.tolist(),absolute_goal_base_m=pose[:3,3].tolist(),
            **bound,
            scope='Input translation is a DELTA. Negative margin exceeds nominal shoulder-to-wrist '
                  'length. An inside point need not have a valid IK or clear path.'))
    points=public['body_only_samples']['base_xy_m_and_nearest_edge_mm']
    basexy=xyz[:2]
    values=[]
    for x,y,edge in points:
        d=np.array([x,y])-basexy
        if not np.isfinite(d).all():
            raise ValueError('non-finite sample')
        values.append([x,y,*np.round(1000*d,2).tolist()])
    if not values:
        return public
    return dict(public,coordinate_index=dict(
        tcp_base_m=xyz.tolist(),rows=values,
        columns='same body samples [Base X m, Y m, dX mm, dY mm] from CURRENT TCP. '
                'Not object motion; no load, obstacle or support validation. No preference or authorization.'))


class Relative:
    def call(self,s,name,args,events):
        original=super().call(s,name,args,events)
        if (s.locked or original.get('execution_unknown') or original.get('error') or
                original.get('halted') or original.get('partial') or
                original.get('executed') is not False or not s.snap or
                original.get('operation_number')!=len(s.ops) or
                original.get('snapshot_id')!=s.snap or s.snap!=args.get('snapshot_id')):
            return original
        route=(name=='plan_tcp_route' and original.get('route_found') is False)
        if not route and not (name in ('check_placement','placement_probes') and
                (original.get('body_only_samples') or {}).get('base_xy_m_and_nearest_edge_mm')):
            return original
        try:
            return annotate(original,geometry(s),route=route)
        except (ArithmeticError,ValueError,TypeError,KeyError,RuntimeError,IndexError):
            return original
