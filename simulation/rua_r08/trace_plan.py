"""Pair only actual execute_plan calls and their model-visible previews. Offline."""
import sys,json,hashlib,math
from pathlib import Path
from rua_r06.reconcile import lines

def audit(root):
    e=lines(next(root.glob('?'*32+'.jsonl')))
    assert e[-1]['kind']=='end'
    plans={}; requests={}; links={}; out=[]; visible={}
    delivered={x['wire'] for x in e if x['kind']=='delivery' and x['accepted_response']}
    by_id={x['id']:x for x in e}
    for x in e:
        k=x['kind']
        if k=='workspace_plan':
            r=x['record']
            assert r['ref'] not in plans
            plans[r['ref']]=r['prediction']
        if k=='preflight':
            turn=x['turn']
            raw=(root/f'{turn}.wire').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==x['wire']
            if x['wire'] not in delivered:
                assert x==e[-2] and not (root/f'{turn}.response').exists()
                continue
            for m in json.loads(raw)['messages']:
                if m['role']!='tool':continue
                try:v=json.loads(m['content'])
                except (ValueError,TypeError):continue
                if not isinstance(v,dict):continue
                ref=v.get('ref')
                if ref in plans and v.get('prediction')==plans[ref]:visible.setdefault(ref,[]).append(turn)
        if k=='workspace_request' and x['tool']=='execute_plan':requests[x['call_id']]=(turn,x['args']['ref'])
        if k=='goal_resolution' and x['cid'] in requests:
            t,ref=requests[x['cid']]
            assert x['ref']==ref
            links[x['cid']]=(t,ref,x['resolved'])
        if k!='receipt' or x['call_id'] not in links:continue
        r=x['result']
        if not r.get('execution'):continue
        t,ref,goal=links.pop(x['call_id'])
        pred=plans[ref]
        cmd,=[v['cmd'] for v in e if v['kind']=='dispatch' and v['execution']==r['execution']]
        assert all(cmd[key]==goal[key]==pred['target'][key] for key in ('xyz','quat'))
        times=visible.get(ref,[])
        assert all(u<=t for u in times)
        delta=r.get('target_minus_actual_world_m')
        out.append(dict(turn=t,execution=r['execution'],ref=ref,full_receipt_turns=list(times),
             complete=pred['end'] is not None,samples=pred['samples'],expected=pred['expected'],
             status=r['status'],reason=r.get('reason'),residual_mm=1000*math.hypot(*delta) if delta else None))
    return dict(run=root.name,paired=out,scope='Full prediction required to count exposure. Partial summaries not excluded. No attribution of belief.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
