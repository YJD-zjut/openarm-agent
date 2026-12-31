"""Developer diagnostic only. Never imported into policy execution."""
from pathlib import Path
import os
import sys
from time import monotonic_ns
import numpy as np
from jsonschema import validate
from backend import put
from rua_r05m.session_binding import fingerprint
from .effects import effects
from .paired_world import Base


def fixture(policy,first,second):
    cfg,api,_,limit=policy.setup()
    assert limit is None
    out=Path(os.environ['R04_OUTPUT'])
    sim=policy.sim_class(cfg)
    ev=dict(observations=[],search=[],calls=[])
    steps=[]
    study=dict(run=sim.run.name,cfg=cfg,schema=fingerprint(api),xy=[first,second],
               role='developer',policy_inference=False,outputs=steps)
    print(sim.run.name,flush=True)
    put(out/'registration.json',study)
    def ask(name,**args):
        tools=policy.tools_for(sim,api)
        policy.validate_arguments(sim,name,args,tools)
        schema,=[x['function']['parameters'] for x in tools if x['function']['name']==name]
        validate(args,schema)
        row=dict(tool=name,args=args,sim_s=float(sim.d.time),start_ns=monotonic_ns())
        try:
            ans=policy.call(sim,name,args,ev)
        except ValueError as exc:
            if name!='prepare_grasp_preview' or str(exc)!='candidate_search_exhausted':
                raise
            ans=dict(error=str(exc))
        row.update(answer=ans,end_ns=monotonic_ns(),sim_end_s=float(sim.d.time))
        steps.append(row)
        print(name,ans.get('reason') or ans.get('error') or ans.get('status'),sim.d.time,flush=True)
        assert not policy.unknown(ans)
        return ans
    try:
        policy.started(sim)
        for channel,destination in enumerate((first,second)):
            if sim.locked:
                return 'locked'
            now=ask('get_robot_snapshot')
            sid=now['snapshot_id']
            through=len(sim.ops)
            # Only this study selects an index. Same measured list exposed to the actor.
            ids=[i for i,v in enumerate(now['surfaces']['d415'])
                 if (int(np.argmin(v['rgb']))==2 if channel==0 else int(np.argmax(v['rgb']))==2)]
            if len(ids)!=1:
                return 'ambiguous_measurement'
            args=dict(snapshot_id=sid,view='d415',index=ids[0])
            plan=ask('prepare_grasp_preview',**args)
            if plan.get('error')=='candidate_search_exhausted':
                assert not sim.locked and len(sim.ops)==through
                plan=ask('prepare_grasp_preview',**args)
            if not plan.get('options'):
                return 'no_preview'
            grasp=ask('execute_grasp_attempt',preview_id=plan['options'][0]['preview_id'],after_operation=through)
            if sim.locked or grasp.get('status')!='completed' or not sim.planner.payload:
                return 'grasp_not_confirmed'
            held=ask('get_robot_snapshot')['snapshot_id']
            xy=dict(x_m=destination[0],y_m=destination[1])
            obs=ask('check_placement',snapshot_id=held,**xy)
            if not obs.get('nominal_route_found'):
                return 'placement_preview_failed'
            place=ask('place_on_support',snapshot_id=held,after_operation=through+1,**xy)
            if sim.locked or place.get('status')!='completed':
                return 'placement_not_complete'
            assert sim.planner.payload is None and sim.planner.allowed is None
        ask('get_robot_snapshot')
        return 'completed'
    finally:
        put(out/'study.json',study)
        put(out/'events.json',ev)
        sim.close()
        put(out/'effects.json',effects(sim.run))


if __name__=='__main__':
    assert len(sys.argv)==1
    result=fixture(Base(task='developer diagnostic only',semantic_port=0),[.28,-.20],[.37,-.08])
    print(result,flush=True)
