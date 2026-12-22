"""Privileged offline second-goal evidence with explicit physical object binding."""
import json
from pathlib import Path
from hashlib import sha256
from r01_a11_score import SIDE


def audit(root):
    root=Path(root)
    ledger,=root.glob('?'*32+'.jsonl')
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    follow,=[e for e in events if e['kind']=='research_followup']
    boundary=next(e['result']['body'] for e in events if e['kind']=='receipt'
                  and e['result'].get('body',{}).get('id')==follow['state_id'])
    path=root/'evaluation/a11.jsonl'
    rows=[r for r in map(json.loads,path.read_bytes().splitlines()) if r['time']>=boundary['time']]
    first=next(r for r in rows if r['terminal'])
    base=first['objects']['21']['xyz'][2]
    def held(r):
        o=r['objects']['21']
        return not o['links'] and o['clearance']>0 and {SIDE[a] for a,b,ok in r['fingers'] if b==21 and ok}=={0,1}
    high=[r for r in rows if held(r) and r['objects']['21']['xyz'][2]-base>.03]
    contact=[r for r in rows if 19 in r['objects']['21']['links']]
    return dict(run=root.name,task=follow,goal_start=boundary['time'],
                physical_binding='R04F blue fixture body21, prior yellow body19; evaluation-only identities',
                max_free_opposed_rise_mm=max((r['objects']['21']['xyz'][2]-base for r in rows if held(r)),default=0)*1000,
                first_over30mm_s=high[0]['time'] if high else None,
                last_over30mm_s=high[-1]['time'] if high else None,
                final_recorded_opposed_free=held(rows[-1]),
                prior_object_contacts=[dict(time=r['time'],index=r['index'],pairs=[v for v in r['pairs'] if set(v[2:4])=={19,21}]) for r in contact],
                post_stop_verified=False,task_success=None,learning_eligibility=None,
                hashes={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest()for p in (ledger,path)},
                scope='Recorded lift/contacts only. Does not restore unknown state or prove sustained safe holding.')


if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1]),indent=2))
