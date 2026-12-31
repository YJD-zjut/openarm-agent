"""Optional read-only report on the agent's own unsuccessful local search.

No retry, tool hint, task or suggested point. All writer logic is inherited.
Only the current selected measurement and this invocation's planner records
are eligible. No estimated object identity is conveyed.
"""
from time import monotonic_ns

from .chain_scope import compatible, preview_scope
from .episode import main
from .first_pairs import summarize
from .west import Historical
from rua_r05m.placement_preview import geometry


def explain(sim, args, before, offset):
    sid, view, index = (args[k] for k in ('snapshot_id','view','index'))
    if not compatible(sim) or before != (sid,len(sim.ops),sim.d.time) or sid != sim.snap:
        return None
    sim.current(sid)
    sample=sim.cameras_by_id[sid,view].identity
    if (sample.state_id!=sid or sample.snapshot_id!=sid or sample.camera!=view
            or sample.time_s!=sim.d.time or sample.frame!='base'):
        return None
    batch=sim.candidates[offset:]
    stats=summarize(batch,sid)
    if not stats:
        return None
    top=sim.views[view][index]['top']
    bound=preview_scope(geometry(sim),top,getattr(sim,'insertion',.010))
    for name in ('contact','approach'):
        excluded=bound[name]['outside_including_solver_tolerance']
        # A native solution would disprove this bound; do not present it.
        allowed={'contact_ik'} if name=='contact' else {'contact_ik','approach_ik'}
        if excluded and set(stats['checked'])-allowed:
            raise ValueError('bound_inconsistent_with_search')
    return dict(snapshot_id=sid,camera=view,surface_index=index,sim_s=float(sample.time_s),
                operation=len(sim.ops), attempts=len(batch),**stats,
                measured_top_base_m=top,orientation_family=bound,
                interpretation='This finite batch, not an authorization failure. '
                'Counts are first failed checks per seed, not unique postures. '
                'Pairs are predicted, not observed contacts. Only the stated geometric '
                'bound can exclude the indicated pose family; no conclusion for other motions.')


class Scoped(Historical):
    def call(self,sim,name,args,events):
        if name!='prepare_grasp_preview':
            return super().call(sim,name,args,events)
        offset=len(sim.candidates)
        before=(sim.snap,len(sim.ops),sim.d.time)
        try:
            # Retain every native option, plan ID, search order and exception
            # other than the public read-side exhausted response below.
            return super().call(sim,name,args,events)
        except ValueError as exc:
            if str(exc)!='candidate_search_exhausted':
                raise
            event=dict(snapshot=sim.snap,start_ns=monotonic_ns())
            try:
                detail=explain(sim,args,before,offset)
            except Exception as failure:
                event['missing_reason']=type(failure).__name__+': '+str(failure)[:80]
                detail=None
            event.update(attached=bool(detail),end_ns=monotonic_ns())
            events.setdefault('local_read',[]).append(event)
            if not detail:
                raise
            return dict(error=str(exc),executed=False,local_search=detail)


if __name__=='__main__':
    main(Scoped)
