"""F237/239 fixed policy prefix. New simulation only, with the existing native writer."""
from io import BytesIO
import json
import os
from pathlib import Path
import time

import numpy as np
from jsonschema import validate
from backend import put,uid
from rua_r08m.effects import solve,brief
from rua_r08m.foundation.native import query_state
from .desktop import local_actor,load,library
from .entry import Routed
from .episode_check import check
from .gap_audit import records
from .independent_check import offline
from .withdraw_check import rebind,remember,no_motion


def source():
    h,p,get=records('188')
    ev=json.loads(get('events.json'))
    ops=json.loads(get('operations.json'))[:3]
    check(h['job']=='R08OF188' and h['termination']==ev['termination']=='context_limit' and
          not h['controller_isolated'] and not h['exception'],'closed episode')
    rows=[v for v in ev['calls'] if v['i']<=12]
    check([v['i'] for v in rows]==list(range(11))+[12] and [v['tool'] for v in rows]==[
          'get_robot_snapshot','prepare_grasp_preview','execute_grasp_attempt','get_robot_snapshot',
          'check_placement','placement_probes','place_on_support','place_on_support',
          'get_robot_snapshot','place_on_support','get_robot_snapshot','prepare_grasp_preview'],
          'known prefix')
    check([x['attempt_id'] for x in ops]==[r['result']['attempt_id'] for r in rows
          if r['result'].get('attempt_id')] and [v['status'] for v in ops]==[
          'completed','stopped','completed'] and no_motion(ops[1]),'operations')
    check(all(r['schema'] and not any(r['result'].get(k) for k in
           ('partial','halted','execution_unknown')) for r in rows),'known calls')
    for r in rows:
        v=r['result']
        if r['i'] in (6,7):
            check(no_motion(v),'known refusal')
        elif r['i']==12:
            check(v.get('error')=='candidate_search_exhausted' and v.get('executed') is False,
                  'known query')
        else:
            check(not v.get('error') and v.get('status') in (None,'completed'),'prior status')
        msg=json.loads(get(str(r['i'])+'.response.json'))['choices'][0]['message']
        f,=[x['function'] for x in msg['tool_calls'] if x['id']==r['id']]
        check(f['name']==r['tool'],'name')
        r['args']=json.loads(f['arguments'])
    sid=rows[-1]['args']['snapshot_id']
    check(sid==rows[-2]['result']['snapshot_id'],'selected snapshot')
    candidates=[v for v in json.loads(get('candidates.json')) if v['snapshot_id']==sid]
    check(all(v['rejected'] for v in candidates[:65]) and candidates[64]['source']=='kdl'
          and 'source' not in candidates[65],'known failure')
    return p,get,rows,candidates[:65]


def run():
    job=Path(os.environ['R04_OUTPUT'])
    check(__debug__ and job.name in ('R08OF237','R08OF239'),'control identity')
    fit=job.name=='R08OF239'
    src,get,rows,bank=source()
    policy=local_actor('samples','journal','seeded','ordinary',workspace='duplex')
    class Angled(Routed,policy.sim_class):
        rotate=True
    policy.sim_class=Angled
    cfg,api,_,limit=policy.setup()
    check(cfg==json.loads(get('config.json')) and limit is None,'scene')
    library()
    load()
    sim=policy.sim_class(cfg)
    print(job.name,sim.run.name,flush=True)
    journal=dict(job=job.name,source=src.name,run=sim.run.name,developer=True,model_calls=0,
                 code=(job/'code').read_text().strip(),score=None,fit_wrist=fit)
    put(job/'origin.json',journal)
    events=dict(observations=[],requests=[],calls=[],search=[])
    policy.started(sim)
    native=policy.open_native(sim,offline,events)

    def call(i,name,args):
        tools=policy.tools_for(sim,api)
        policy.validate_arguments(sim,name,args,tools)
        schema,=[t['function']['parameters'] for t in tools if t['function']['name']==name]
        validate(args,schema)
        cid=uid()
        start=time.monotonic_ns()
        raw=native.invoke(i,cid,name,args)
        value={k:y for k,y in raw.items() if not k.startswith('_')}
        events['calls'].append(dict(i=i,tool=name,args=args,id=cid,schema=True,result=value,
                                  start_ns=start,returned_ns=time.monotonic_ns()))
        print(i,name,value.get('status'),value.get('reason',value.get('error')),sim.d.time,flush=True)
        check(not native.owner.isolated and not policy.unknown(value),'unknown execution')
        return value

    try:
        seen={}
        for r in rows[:-1]:
            args=rebind(r['args'],seen)
            before=query_state(sim)
            prev=r['result']
            if 'snapshot_id' in args:
                check((sim.snap!=args['snapshot_id'])==(prev.get('error')=='stale_snapshot'),
                      'stale binding')
            new=call(r['i'],r['tool'],args)
            check(not sim.locked and not new.get('partial') and not new.get('halted')
                  and prev.get('status')==new.get('status'),'changed execution')
            if no_motion(prev):
                after=query_state(sim)
                check(no_motion(new) and prev.get('error')==new.get('error') and
                      prev.get('reason')==new.get('reason') and before[2:]==after[2:] and
                      (before==after if prev.get('error') else after[1]==before[1]+1),
                      'refusal changed')
            else:
                remember(prev,new,seen)
        r=rows[-1]
        args=rebind(r['args'],seen)
        if fit:
            args['fit_wrist']=True
        stamp=sim.d.time
        old=json.loads(get(r['args']['snapshot_id']+'.json'))
        check(old['sim_time']==stamp and old['joint_state']==sim.get_robot_state()['joint_state'],
              'encoder and time')
        pos=len(sim.candidates)
        before=query_state(sim)
        offer=call(12,r['tool'],args)
        check(query_state(sim)==before,'preview changed scene')
        def prefix(a):
            return [{k:y for k,y in x.items() if k not in ('snapshot_id','entry_search')} for x in a]
        attempts=sim.candidates[pos:]
        equal=json.loads(json.dumps(prefix(attempts[:65])))==prefix(bank)
        journal['original_search_equal']=equal
        if not fit:
            check(equal,'different search')
        else:
            check([v['seed'] for v in attempts[:64]]==[v['seed'] for v in bank[:64]],'seed order')
        journal.update(encoder_equal=True,at_s=stamp,original_count=len(bank),
                       attempts=len(sim.candidates)-pos,preview=offer)
        options=offer.get('options',[])
        if options:
            check(options[0].get('orientation_source')=='supplemental_projected_width' or fit,'type')
            result=call(13,'execute_grasp_attempt',dict(preview_id=options[0]['preview_id'],
                         after_operation=len(sim.ops)))
            journal['effect']={k:result.get(k) for k in
                    ('attempt_id','status','partial','reason','halted','stages','error')}
    finally:
        native.close()
        journal.update(sim_s=sim.d.time,locked=sim.locked,isolated=native.owner.isolated)
        put(job/'control.json',journal)
        put(sim.run/'events.json',events)
        sim.close()
    with np.load(BytesIO(get('physics.npz'))) as a,np.load(sim.run/'physics.npz') as b:
        n=int((a['time']<=stamp+1e-9).sum())
        journal['rows']=n
        journal['prefix_exact']={k:np.array_equal(a[k][:n],b[k][:n]) for k in a.files}
    journal['physical']={}
    for k,group in solve(sim.run).items():
        tail=[x for x in group if x['t']>=stamp-1e-8]
        if tail:
            v=brief(tail)
            end=v.pop('end')
            v.pop('first_hand_and_table')
            v['end_counts']=[end[x] for x in ('pad_pairs','table','n_other')]
            journal['physical'][k]=v
    put(job/'effects.json',journal)
    print('closed',journal.get('effect'),journal['prefix_exact'],flush=True)


if __name__=='__main__':
    run()
