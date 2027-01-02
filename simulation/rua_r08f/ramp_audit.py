"""Offline only. Reconcile measured motion, handoff, and actual planner references."""
import json
from hashlib import sha256
from pathlib import Path
import numpy as np
from .descent_pair import TRACE,check,run_dir,lines,sealed,read
from .pad_audit import closure,wire
from .jaw_response import response
from .ramp_pair import ramp_records
from r01_a11_guard import PAD,SIDE


def fixed(tag):
    d=Path('rua_r08f')/tag
    if tag=='F300':
        p=run_dir('SF300')
        return p,sealed(p,d)
    p=Path('runs')/json.loads((d/'report.json').read_bytes())['run']
    items=(l.split('  ',1) for l in (d/'originals.sha256').read_text().splitlines())
    hashes={path:h for h,path in items}
    def check_file(name):
        f=p/name
        check(sha256(f.read_bytes()).hexdigest()==hashes[str(f)],name)
        return f
    return p,check_file


def history(f,e):
    latest=wire(f,e,31)
    check(latest['ref']=='p4','receipt')
    p={x['record']['ref']:x['record'] for x in e if x['kind']=='workspace_plan'}
    actions={x['turn']:x for x in e if x['kind']=='notebook_rpc'}
    r=actions[32]
    old=r['args']['ref']
    raw=f('33.wire').read_bytes()
    pre,=[x for x in e if x['kind']=='preflight' and x['turn']==33]
    check(pre['wire']==sha256(raw).hexdigest(),'view')
    n=json.loads(next(x['content'] for x in reversed(json.loads(raw)['messages']) if x['role']=='tool'))
    stop=n['output']['stop']
    check(r['tool']=='follow_plan' and old=='p2' and stop['output']['error']=='stale plan'
          and n['components'][0]['call_id']==r['child'] and n['components'][0]['execution'] is None
          and stop['body']['id']==latest['state']!=p[old]['state']
          and latest['args']==p['p4']['args']==actions[34]['args'] and actions[34]['tool']=='move',
          'history')
    return dict(rejected=old,previous=p[old]['args'],not_sent=n['components'][0],
                seen_turn_31=latest['ref'],new_move_turn_34=actions[34]['args'])


def carried(rs,body):
    # Compare with the first carry state (after close). Finger housing and
    # active pads are reported separately; side identity alone is insufficient.
    def active(v):
        touched=set()
        for g,h,b,c,*_,slot in v['pairs']:
            if slot<0:continue
            if b in SIDE and c==body:touched.add(g)
            if c in SIDE and b==body:touched.add(h)
        return set(PAD)<=touched
    rel=np.array([r['objects'][str(body)]['rel'] for r in rs])
    dr=np.linalg.norm(rel-rel[:1],axis=1)*1000
    opposed=[{SIDE[a] for a,b,ok in v['fingers'] if ok and b==body}=={0,1} for v in rs]
    return dict(solves=len(rs),max_in_hand_motion_mm=float(dr.max()),
                end_in_hand_motion_mm=float(dr[-1]),active_two_pads=sum(map(active,rs)),
                both_sides=sum(opposed),table_solves=sum(
                1 in v['objects'][str(body)]['links'] for v in rs))


def study(tag):
    p,f=fixed(tag)
    for name in (next(p.glob('?'*32+'.jsonl')).name,'control/audit.jsonl','re_window.json',
                 'evaluation/a11.jsonl','clock.jsonl',TRACE):
        f(name)
    ev,ops=read(p)
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'] and not ev[-1]['locked']
          and all(op['receipt']['status']=='segment_finished' and not op['error'] for op in ops),
          'unverified')
    rows=lines(f('evaluation/a11.jsonl'))
    trace=lines(f(TRACE))
    ramp=json.loads(f('re_window.json').read_bytes()).get('ora_ramp',False)
    check(ramp==(tag!='F297'),'different driver')
    pairs=[]
    start=next(k for k,o in enumerate(ops) if o['action']=='close')
    driver=ramp_records(p,ops[start:]) if ramp else []
    for i,op in enumerate(ops):
        if op['action']!='close': continue
        j=next(k for k in range(i+1,len(ops)) if ops[k]['action']!='carry')
        check(j>=i+2 and ops[j]['action']=='release','missing handoff')
        report=response(p,ops,rows,trace,ops[j])
        body=report['body']
        key={x['receipt']['execution'] for x in ops[i+1:j]}
        rs=[r for r in rows if r['key'][0] in key and not r['terminal']]
        check(len(rs)==25*(ops[j]['start']-op['end']),'incomplete trace')
        q=[]
        for x in trace[op['start']:ops[j]['end']]:
            q.append([1000*x['state'][8],-1000*x['state'][9]])
        q=np.array(q)
        check(q.shape==(ops[j]['end']-op['start'],2) and np.isfinite(q).all(),'travel')
        pads=closure(op,rows)
        pairs.append(dict(body=body,close={k:pads[k] for k in ('both_pad_samples',
              'closure_samples','both_pads_at_end')},
              carry=carried(rs,body),max_interval_end_asymmetry_mm=float(abs(q[:,0]-q[:,1]).max()),
              before_open_joint_mm=report['observed'][0]['joint_travel_mm'],
              handoff={k:v for k,v in report.items() if k!='observed'}))
    out=dict(tag=tag,run=p.name,ramp=ramp,pairs=pairs,driver=driver)
    if tag=='F300':
        out['history']=history(f,ev)
        m=json.loads(Path('rua_r08f/F300/report.json').read_bytes())['notebook']['motion']
        check(len(m)==len(ops)-1,'actuation')
        out['turns_with_sample_before_last_payload']=[x['turn'] for x in m if x['last_payload']['samples']]
    return out


if __name__=='__main__':
    print(json.dumps(dict(runs=[study(t) for t in ('F297','F299','F300')],
        scope='Autonomous F300 changes the path and release choices. Only F297 and F299 '
              'are matched intents. Handoff indices start at zero. Actuator offset is not force. '
              'No simulator state in policy or device claim.'),indent=1,allow_nan=False))
