"""Offline: separate the protected event from receipt integrity and subsequent reads."""
import sys,json
from pathlib import Path
import mujoco
from rua_r05.signal_history import check,one

def audit(root):
    model=mujoco.MjModel.from_xml_path(str(root/'actual.xml'))
    last=json.loads((root/'control/audit.jsonl').read_bytes().splitlines()[-1])
    receipt=last['receipt']
    exe=receipt['execution']
    rows=[r for r in map(json.loads,(root/'evaluation/a11.jsonl').open()) if r['key'][0]==exe]
    linked=[r for r in rows if set(r['objects']['21']['links'])-{1}]
    check(receipt['first']['sample']==linked[0]['index'],'first mismatch')
    pairs=[p for r in linked for p in r['pairs'] if set(p[2:4])=={21,24}]
    check(pairs and all(model.geom_bodyid[i]==b for p in pairs for i,b in zip(p[:2],p[2:4])),'model')
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    i=one(i for i,t in enumerate(events) if t['kind']=='dispatch' and t['execution']==exe)
    check(not any(t['kind']=='dispatch' for t in events[i+1:]),'subsequent dispatch')
    last_turn=next(t['turn'] for t in reversed(events[:i]) if t['kind']=='preflight')
    post=[]
    for t in events[i+1:]:
        if t['kind']!='preflight':continue
        w=json.loads((root/f"{t['turn']}.wire").read_bytes())
        tools=sorted(f['function']['name'] for f in w['tools'])
        check(tools==['last_receipt','past_view'],'unexpected authority')
        post.append(t['turn'])
    return dict(turn=last_turn,receipt=receipt,command=events[i]['cmd'],bodies={str(b):model.body(b).name for b in (21,24)},
        first_pair=pairs[0],linked_indices=[r['index'] for r in linked],
        minimum_pair_distance_m=min(p[4] for p in pairs),last_sample=rows[-1]['index'],
        last_fingers=rows[-1]['fingers'],last_links=rows[-1]['objects']['21']['links'],
        post_read_only=post,ack=json.loads(json.loads((root/f'{last_turn+1}.wire').read_bytes())['messages'][-1]['content'])['receipt'])
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
