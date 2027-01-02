"""F296. Reconcile release targets, real travel and support in sealed traces.

Only offline. Neither a worker stop nor a single zero reading is an outcome.
"""
from pathlib import Path
import json
import numpy as np
from .descent_pair import TRACE,check,run_dir,lines,sealed
from .pad_audit import source,wire,closure
from .opening_pair import opening
from r01_a11_guard import SIDE


def response(root,ops,rows,trace,op):
    i,j=op['start'],op['end']
    group=[r for r in rows if r['key'][0]==op['receipt']['execution']]
    check(group[-1]['terminal'] and len(group)==25*(j-i)+1,'clock')
    obj,={b for a,b,ok in group[0]['fingers']}
    obs=[]
    for k in range(i,j+1):
        t=trace[k-1]
        r=group[(k-i)*25]
        state=t['state']
        check(t['step']==k and abs(state[0]-r['time'])<1e-8,'time')
        q=np.array([state[8],-state[9]])
        span=np.linalg.norm(np.subtract(*r['pads']))
        ctrl=np.array(r['ctrl'][-2:])*[1.,-1.]
        check(abs(span-q.sum()-.007)<1e-8,'jaw reading')
        obs.append(dict(step=k,tcp=r['tcp'],joint_travel_mm=(1000*q).tolist(),
            command_at_solve_mm=(1000*ctrl).tolist(),pad_center_span_mm=float(span*1000)))
    facts=[]
    for v in group[:-1]:
        g=v['objects'][str(obj)]
        both={SIDE[a] for a,b,ok in v['fingers'] if ok and b==obj}=={0,1}
        facts.append(dict(both=both,table=1 in g['links'],clearance=g['clearance'],
                     index=v['index'],t=v['time'],fault=v['error']))
    def first(predicate):return next((k for k,v in enumerate(facts) if predicate(v)),None)
    return dict(run=root.name,body=obj,start=i,end=j,cmd=op['cmd'],status=op['receipt']['status'],
        pre_open_ctrl_mm=[1000*v for v in next(r for r in reversed(rows) if r['terminal']
                            and abs(r['time']-group[0]['time'])<1e-9)['ctrl'][-2:]],
        observed=obs,first_no_table=first(lambda v:not v['table']),
        first_not_paired=first(lambda v:not v['both']),
        neither=[v for v in facts if not v['table'] and not v['both']],
        peak_lift_during_open_mm=1000*max(v['clearance'] for v in facts),
        max_tcp_rise_mm=1000*max(r['tcp'][2]-group[0]['tcp'][2] for r in group),
        solved_n=len(facts),tail_table=1 in group[-1]['objects'][str(obj)]['links'])


def audit():
    releases=[]
    for tag in ('SF254','SF261','SF266','SF295','SF297'):
        root=(run_dir(tag) if tag!='SF297' else
              Path('runs')/json.load(open('rua_r08f/F297/report.json'))['run'])
        if tag=='SF297':
            from hashlib import sha256
            hashes={p:h for h,p in (s.split('  ',1) for s in
                    Path('rua_r08f/F297/originals.sha256').read_text().splitlines())}
            def fixed(name):
                f=root/name
                check(sha256(f.read_bytes()).hexdigest()==hashes[str(f)],name)
                return f
        else:
            fixed=sealed(root,Path('rua_r08f')/tag[1:])
        ops=lines(fixed('control/audit.jsonl'))
        rows=lines(fixed('evaluation/a11.jsonl'))
        trace=lines(fixed(TRACE))
        for op in ops:
            if op['action']=='release' and 'release_continuity' in op['cmd']:
                releases.append(dict(tag=tag,**response(root,ops,rows,trace,op)))
    summary,f,e,a=source('SF295')
    delivered=[]
    for turn in (3,4):
        r=wire(f,e,turn)
        x,=[v for v in e if v['kind']=='osc_estimate' and v['ref']==r['ref']]
        check(x['public']==r['unloaded_direct_osc'] and x['state']==r['state']
              and x['snapshot']==r['snapshot'],'altered display')
        delivered.append(dict(turn=turn,ref=r['ref'],target=r['args'],projected=x['projection'],
                              display=x['public']['pad_projection']))
    chosen,=[v['args']['ref'] for v in e if v['kind']=='notebook_rpc' and v['tool']=='execute_plan']
    check(chosen=='p2' and a[1]['cmd']==wire(f,e,4)['prediction']['target'] and
          wire(f,e,5)['execution']==a[1]['receipt']['execution'],'choice')
    return dict(releases=releases,visible_to_model=delivered,selected=chosen,closure=summary['closures'],
        scope='Sealed worker diagnostics only. Index from first solve at zero. '
              'A pose is not an execution receipt. No original suffix was sent again.')


if __name__=='__main__':
    print(json.dumps(audit(),indent=1,allow_nan=False))
