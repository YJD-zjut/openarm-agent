"""Pair native initial searches, not an actor trial or moving-body validation."""
import json
import os
from pathlib import Path
from copy import deepcopy
from hashlib import sha256

import numpy as np

from .episode import inspect_policy, HERE
from .west import Historical
from .scope import Scoped,explain
from .reference import Referenced
from .first_pairs import summarize


def digest(x):
    return sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()


def exercise(policy, yellow):
    experiment=policy(task=(HERE/'relocate.txt').read_text().strip(),semantic_port=0)
    cfg,api,task,limit=experiment.setup()
    assert limit is None
    sim=experiment.sim_class(cfg)
    ev=dict(observations=[],search=[],calls=[])
    try:
        experiment.started(sim)
        snapshot=experiment.call(sim,'get_robot_snapshot',{},ev)
        sid=snapshot['snapshot_id']
        objects=snapshot['surfaces']['d415']
        indexes=[i for i,obj in enumerate(objects) if (obj['rgb'][0]>obj['rgb'][2])==yellow]
        idx,=indexes
        args=dict(snapshot_id=sid,view='d415',index=idx)
        state=(sid,len(sim.ops),sim.d.time)
        before=tuple(a.copy() for a in (sim.d.qpos,sim.d.qvel,sim.d.ctrl))
        batches=[]
        for _ in range(2 if yellow else 1):
            offset=len(sim.candidates)
            try:
                reply=experiment.call(sim,'prepare_grasp_preview',args,ev)
            except ValueError as e:
                assert policy==Historical and str(e)=='candidate_search_exhausted'
                reply=dict(error=str(e))
            rows=sim.candidates[offset:]
            assert rows and state==(sim.snap,0,sim.d.time) and not sim.ops
            assert all(np.array_equal(a,b)for a,b in zip(before,(sim.d.qpos,sim.d.qvel,sim.d.ctrl)))
            assert not sim.planner.payload and not sim.planner.allowed and not sim.locked
            clean=[{k:v for k,v in r.items() if k!='snapshot_id'} for r in rows]
            options=[]
            for option in reply.get('options',[]):
                assert option['preview_id'] in sim.previews
                options.append({k:v for k,v in option.items() if k!='preview_id'})
            batches.append(dict(count=len(rows),seeded_rows=digest(clean),error=reply.get('error'),
                                options=options,evidence=reply.get('local_search')))
            if reply.get('error') and policy!=Historical:
                assert not options and not reply['executed'] and not sim.previews
                detail=reply['local_search']
                assert sum(detail['checked'].values())==len(rows) and detail['attempts']==len(rows)
                assert not explain(sim,args,(sid,1,sim.d.time),offset)
                assert not explain(sim,dict(args,snapshot_id='stale'),state,offset)
                assert not summarize(rows+[dict(rows[-1],stage='clear')],sid)
                assert not summarize([dict(rows[0],snapshot_id='stale')],sid)
        return dict(run=sim.run.name,api=digest(api),cfg=cfg,batches=batches,events=ev.get('local_read'))
    finally:
        sim.close()


class East(Scoped):
    setup=Referenced.setup


if __name__=='__main__':
    for k in (Historical,Scoped):
        a=k(task='test',semantic_port=0)
        inspect_policy(a,k.sim_class)
    assert Scoped.sim_class is Historical.sim_class is Referenced.sim_class
    assert Scoped.writes==Historical.writes and 'prepare_grasp_preview' not in Scoped.writes
    results={}
    for cls,choice in [(Historical,True),(Scoped,True),(East,False)]:
        result=exercise(cls,choice)
        print(cls.__name__,result['run'],[v['error'] for v in result['batches']],flush=True)
        results[cls.__name__]=result
        Path(os.environ['R04_OUTPUT'],cls.__name__+'.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    a,b,c=results.values()
    assert a['api']==b['api']==c['api'] and a['cfg']==b['cfg']
    assert [{**x,'evidence':None}for x in b['batches']]==a['batches']
    first,second=b['batches']
    assert first['error']=='candidate_search_exhausted' and second['options']
    assert not first['evidence']['orientation_family']['contact']['outside_including_solver_tolerance']
    assert c['batches'][0]['evidence']['orientation_family']['contact']['outside_including_solver_tolerance']
    print('paired preview equality; second batch feasible; disjoint true outside-family case')
