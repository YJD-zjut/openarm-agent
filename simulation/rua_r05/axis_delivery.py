"""Replay archived delivery only; never run a decision or action."""
import json,sys
from pathlib import Path
from hashlib import sha256
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r05.signal_history import check,one


def verify(pred):
    axes=pred['goal_axes']
    a=np.array(axes['approach_world'])
    j=np.array(axes['jaw_axis_world'])
    rot=Rotation.from_quat(pred['target']['quat'])
    np.testing.assert_allclose(rot.apply([[0,0,1],[0,1,0]]),[a,j],atol=1e-14,rtol=0)
    if pred.get('aperture'):
        p,q=pred['aperture']['inner_faces_world_m']
        v=np.subtract(q,p)
        return float(abs(v@j)/np.linalg.norm(v))


def audit(root):
    ledger=one(root.glob('?'*32+'.jsonl'))
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    check(events[-1]['kind']=='end','session incomplete')
    cfg=one(e for e in events if e['kind']=='r05_config')
    check(cfg['pose_axes'] and cfg['directed_empty'],'config')
    plans={}
    rows=[]
    for e in events:
        if e['kind']=='workspace_plan':
            plan=e['record']
            check(plan['ref'] not in plans,'duplicate')
            plans[plan['ref']]=plan
        if e['kind']!='preflight':continue
        n=e['turn']
        blob=(root/f'{n}.wire').read_bytes()
        check(sha256(blob).hexdigest()==e['wire'],'preflight')
        wire=json.loads(blob)
        delivered=[]
        for m in wire['messages']:
            if m['role']!='tool' or not isinstance(m['content'],str):continue
            try:body=json.loads(m['content'])
            except ValueError:continue
            if not isinstance(body,dict) or not isinstance(body.get('prediction'),dict):continue
            pred=body['prediction']
            if 'goal_axes' not in pred:continue
            ref=body['ref']
            plan=plans[ref]
            check(all(body[k]==plan[k] for k in ('state','snapshot','args','prediction')),'changed preview')
            delivered.append(dict(ref=ref,cid=m['tool_call_id'],jaw_alignment=verify(pred)))
        response=root/f'{n}.response'
        calls=None
        if response.exists():
            msg=json.loads(response.read_bytes())['choices'][0]['message']
            calls=[dict(cid=c['id'],name=c['function']['name'],args=c['function']['arguments'])
                   for c in msg.get('tool_calls') or []]
        rows.append(dict(turn=n,full_tool_previews=delivered,calls=calls))
    return dict(run=root.name,ledger_sha256=sha256(ledger.read_bytes()).hexdigest(),
                previews={k:v['args'] for k,v in plans.items()},turns=rows)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
