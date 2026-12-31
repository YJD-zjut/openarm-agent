"""Synthetic protocol controls plus a new, isolated movement. No model service."""
import json
import sys
import threading
from pathlib import Path
import os
import numpy as np
from backend import put
from study import run
from rua_r08f.runtime import Owner
from .pilot import Pilot
from .signals import observable, PRIVATE
from .context import index
from .upstream import library


def checks():
    calls=[]
    live=Owner('CONTROL', lambda *args,**kw:calls.append(kw))
    def invoke(n):
        return live.invoke(n,'test',{},lambda *a:dict(status='unknown'),
                           origin='native',snapshot=None)
    assert live.withdraw('draft') and not live.withdraw('draft')
    def denied(name):
        try:
            invoke(name)
        except RuntimeError:
            return True
        return False
    assert denied('draft')
    bad=[]
    t=threading.Thread(target=lambda:bad.append(denied('wrong_thread')))
    t.start()
    t.join()
    assert bad==[True]
    assert invoke('fault')['status']=='unknown' and live.isolated
    assert denied('fault') and denied('unknown_successor')
    assert [v['stage'] for v in calls]==['withdrawn','committed','returned']


def load(p):
    return json.loads(p.read_bytes())


def check_sensor(r):
    if isinstance(r,list):
        for x in r:
            check_sensor(x)
    if isinstance(r,dict):
        assert not (r.keys() & PRIVATE),(r.keys() & PRIVATE)
        for x in r.values():
            check_sensor(x)


def main(baseline,second,mode,*,fixture=Pilot,case=None):
    out=Path(os.environ['R04_OUTPUT'])
    checks()
    library()
    for p in (baseline,second):
        ev=load(p/'events.json')
        for q in ev['calls']:
            check_sensor(observable(q['result']))
    command=load(baseline/'operations.json')[0]['intent']
    assert command['action']=='move_relative'
    class Synthetic(fixture):
        def begin(self,sim,hist,ev):
            result=super().begin(sim,hist,ev)
            path=sim.run/'registration.json'
            put(path,dict(load(path),model='SYNTHETIC control, no deployment',budget='no inference'))
            return result
    policy=Synthetic(task='Synthetic protocol and single move fixture, not a model trial.',semantic_port=0)
    policy.initial_feedback=mode
    if case:
        policy.case=case
    cfg,api,_,_=policy.setup()
    old=load(baseline/'0.request.json')
    assert {v['function']['name'] for v in old['tools']}<={v['function']['name'] for v in api}
    assert load(baseline/'config.json')==cfg
    assert 'max_tokens' not in old
    origin=threading.get_ident()
    seen=[]
    def protocol(data):
        i=len(seen)
        proposal=origin!=threading.get_ident()
        assert len(seen)<9 and 'max_tokens' not in data
        seen.append(dict(i=i,proposal=proposal))
        prev=next((json.loads(m['content']) for m in reversed(data['messages']) if m['role']=='tool'),None)
        spec=None
        if proposal:
            if mode=='unknown':
                raise ConnectionError('synthetic unknown')
            # A write proposal must never reach the body or mutate after_operation.
            if mode=='visual':
                assert data['tools']==[]
            else:
                spec=('execute_robot_action',dict(command,after_operation=1))
        elif i==0:
            spec=('get_robot_snapshot',{})
        elif i==1:
            spec=('execute_robot_action',command)
        elif i==3:
            check_sensor(prev)
            assert prev['feedback_during']['evidence_id']!=prev['feedback_end']['evidence_id']
            assert len(data['messages'][-1]['content'])==8
            if mode=='visual':
                assert not prev['uncommitted']['calls']
            else:
                assert prev['uncommitted']['calls'][0]['call_id']=='fake2'
            spec=('review_feedback',dict(evidence_id=prev['feedback_end']['evidence_id'],camera='d435',pixels=[[320,240]]))
        elif i==4:
            assert prev['points'] and not prev['action_snapshot']
            spec=('get_robot_snapshot',{})
        elif i==5:
            assert 'full_receipt' in next(json.loads(m['content']) for m in data['messages'] if m['role']=='tool')
            spec=('full_receipt',dict(call_id='fake0'))
        elif i==6:
            assert prev['historical'] and 'surfaces' in prev['receipt']
            spec=('execution_state',{})
        elif i==7:
            check_sensor(prev)
        else:
            raise AssertionError(i)
        msg=dict(role='assistant',content='Synthetic control')
        if spec:
            msg.update(tool_calls=[dict(type='function',id=f'fake{i}',function=dict(name=spec[0],arguments=json.dumps(spec[1])))])
        return dict(choices=[dict(message=msg,finish_reason='tool_calls' if spec else 'stop')],
                    profile=policy.profile,usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2),
                    synthetic=True,capacity=2)
    if mode=='unknown':
        policy.initial_feedback='live'
    path=run('R08F-control',model=protocol,limit=None,experiment=policy)
    ev=load(path/'events.json')
    print(ev['termination'],ev.get('exception'),seen,flush=True)
    assert not ev.get('native_close_error')
    ops=load(path/'operations.json')
    assert len(ops)==1 and ops[0]['status']=='completed'
    with np.load(path/'physics.npz') as now,np.load(baseline/'physics.npz') as ref:
        # Terminal 1.2 s hold in timing04.follow belongs to this one-move
        # fixture only. E5 continued with another command at this boundary.
        n=int((now['time']<=ops[0]['actual_after']['sim_time']+1.e-8).sum())
        assert n==155
        for field in now:
            assert np.array_equal(now[field][:n],ref[field][:n]),field
    trace=[json.loads(line) for line in (path/'runtime.jsonl').read_text().splitlines()]
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    assert all(not (r.get('stage')=='committed' and r.get('cid')=='fake2') for r in trace)
    if mode=='unknown':
        assert ev['termination']=='delivery_unknown' and len(seen)==3
    else:
        assert len(seen)==8 and ev['termination']=='stop' and len(ev['requests'])==8
        assert any(r.get('stage')=='withdrawn' and r['cid']=='fake2' for r in trace)==(mode!='visual')
        assert len([r for r in trace if r['event']=='draft_reply'])==1
    assert [r['i'] for r in seen if r['proposal']]==[2]
    put(out/'control.json',dict(run=path.name,termination=ev['termination'],mode=mode,
        model_calls=0,synthetic_protocol=True,matched_physics_rows=n,trace=trace,
        offline_only=['unknown_isolated','duplicate','foreign_thread','withdrawn','all_E5_E6_tool_results_filtered']))
    print('OK',n,flush=True)
    return path


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
