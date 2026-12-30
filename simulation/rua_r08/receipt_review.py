"""Offline link from user-selected samples through delivered tool payloads to physical dispatch."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from rua_r06.reconcile import lines,check
from rua_r08.relations import compare,endpoint,matching

def inspect(p,tag):
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','terminal')
    delivered={e['wire'] for e in ev if e['kind']=='delivery' and e['accepted_response']}
    config,=[e for e in ev if e['kind']=='r05_config']
    check(config["tag"]==tag,"tag")
    attempt=p.parent/("g-attempt-"+tag)
    hashes={k:v for v,k in (s.split("  ",1) for s in (Path("rua_r08/results")/tag/"originals.sha256").read_text().splitlines())}
    check(hashlib.sha256(attempt.read_bytes()).hexdigest()==hashes[attempt.name] and hashlib.sha256(next(p.glob("?"*32+".jsonl")).read_bytes()).hexdigest()==hashes[p.name+"/"+next(p.glob("?"*32+".jsonl")).name],"manifest")
    config=json.loads(attempt.read_bytes())
    samples=[];plans={};arrivals={};actions=[];origins={}
    for e in ev:
        k=e['kind']
        if k=='sample':snap=e;samples=[]
        if k=='research_followup':samples=[]
        if k=='receipt' and matching(e['result'],snap['state'],snap['snapshot_id']):
            samples.append((e['call_id'],e['result']))
        if k=='workspace_plan':
            r=e['record'];pred=r['prediction'];ref=r['ref']
            check(ref not in plans,'duplicate')
            info=None
            if samples and pred['end'] is not None:
                check(snap['snapshot_id']==r['snapshot'] and snap['state']['id']==r['state'],'binding')
                with np.load(p/f"{snap['source_index']}.npz",allow_pickle=False) as data:
                    hand=endpoint(p/'actual.xml',data,e['joints'],pred)
                info=compare(hand,samples,spans=config['report_spans'])
            plans[ref]=dict(expected=info,goal=pred['target'])
        if k=='preflight':
            t=e['turn'];raw=(p/f'{t}.wire').read_bytes()
            check(hashlib.sha256(raw).hexdigest()==e['wire'] and e['wire'] in delivered,'delivery')
            for m in json.loads(raw)['messages']:
                if m['role']!='tool' or 'visible_pad_intervals' not in m['content']:continue
                v=json.loads(m['content'])
                if 'visible_pad_intervals' not in v:continue
                ref=v['ref']
                check(v['visible_pad_intervals']==plans[ref]['expected'] and v['prediction']['target']==plans[ref]['goal'],'mismatch')
                arrivals.setdefault(ref,[]).append(t)
        if k=='workspace_request' and e['tool']=='execute_plan': origins[e['call_id']]=e['args']['ref']
        if k=='goal_resolution' and e['cid'] in origins:check(origins[e['cid']]==e['ref'],'resolution')
        if k=='dispatch':
            refs=[r for r,v in plans.items() if all(e['cmd'].get(key)==v['goal'][key] for key in ('xyz','quat'))]
            actions.append(dict(turn=t,execution=e['execution'],same_pose=refs,prior_receipts=[r for r in refs if r in arrivals],cmd=e['cmd']))
    return dict(run=p.name,report_spans=config['report_spans'],first={k:v[0] for k,v in arrivals.items()},
                receipts={k:plans[k]['expected'] for k in arrivals},actions=actions,
                scope='Exact tool payload in accepted model input; matching goal does not prove intent or use.')
if __name__=='__main__':print(json.dumps(inspect(Path(sys.argv[1]),sys.argv[2]),indent=2))
