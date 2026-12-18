"""D34 isolated developer counterfactual. No privileged inputs to the controller."""
import json
from pathlib import Path
from r03d_place import Place,Body,pins

def probe(s,paced=False):
    src=Path('r03c_data/D33')
    rows=map(json.loads,next(src.glob('?'*32+'.jsonl')).read_bytes().splitlines())
    actions=[e['intent'] for e in rows if e['kind']=='decision' and e['intent']['name'] in ('move','gripper','lower_until_support')]
    assert [o['name'] for o in actions]==['move','gripper','move','move','lower_until_support']
    def issue(k,name,args):
        r=s.actor(str(k),name,args)
        print(k,name,r['status'],s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    s.source='replay'
    for i,o in enumerate(actions[:-1]):
        if not issue(i,o['name'],o['args']):return
    t=(s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()
    if len(t)!=83 or t!=(src/'evaluation/trace.jsonl').read_bytes().splitlines()[:83]:
        raise RuntimeError('unmatched prefix')
    s.source='deterministic'
    lower=actions[-1]['args']
    alt=lower['xyz_m'][:2]+actions[0]['args']['xyz_m'][2:]
    if not issue('land','lower_until_support',lower if paced else dict(lower,xyz_m=alt)):return
    if not s.current()['contact_checks']['supported']:return
    if not issue('release','gripper',dict(command='open')):return
    if not s.current()['contact_checks']['empty']:return
    if issue('withdraw','move',actions[3]['args']):
        issue('tail','maintain_pose',dict(reference='last_target',steps=12))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--paced",action="store_true")
    paced=parser.parse_args().paced
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced' if paced else 'table_anchor'))
    try:
        s=Place(b,'conditional')
        try:probe(s,paced)
        finally:s.close()
    finally:b.close()
