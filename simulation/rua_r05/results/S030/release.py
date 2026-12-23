"""Closed-run release transition and actual historical retrieval. No policy input."""
import base64,io,json,sys
from hashlib import sha256
from pathlib import Path
from PIL import Image
import numpy as np
from r01_a11_score import SIDE

def inspect(p):
    ledger,=p.glob('?'*32+'.jsonl')
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    ops=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    scans={}
    for row in map(json.loads,open(p/'evaluation/a11.jsonl')):
        scans.setdefault(row['key'][0],[]).append(row)
    records=[]
    for i,a in enumerate(ops):
        if a['action']!='release':continue
        rec=a['receipt']
        rows=scans[rec['execution']]
        target,={str(body) for _,body,ok in rows[0]['fingers'] if ok}
        assert len(rows)==rec['steps']*25+1
        assert rows[-1]['terminal'] and rows[-1]['time']==a['sim_time']
        assert target in rows[0]['objects']
        checks=[]
        for x in rows:
            obj=x['objects'][target]
            fingers={SIDE[g] for g,b,ok in x['fingers'] if str(b)==target and ok}
            checks.append(dict(index=x['index'],time=x['time'],table=1 in obj['links'],
                fingers=sorted(fingers),gap_mm=1000*obj['clearance'],error=x['error']))
        errors=[x for x in checks if x['error']]
        assert [[x['index'],x['error']] for x in errors]==a['errors']
        first=errors[0] if errors else None
        if first:
            assert first['index']==rec['first']['sample']
        restored=next((x for x in checks if first and x['time']>first['time'] and x['table']),None)
        records.append(dict(execution=rec['execution'],target=target,command=a['cmd'],start=a['start'],
            end=a['end'],pre=ops[i-1].get('table_phases'),status=rec['status'],first=first,
            invalid_samples=len(errors),next_table=restored,terminal=checks[-1],
            table_return_ms=1000*(restored['time']-first['time']) if restored else None))
    return records

if __name__=='__main__':
    p=Path(sys.argv[1])
    records=inspect(p)
    ms=json.loads((p/'67.wire').read_bytes())['messages']
    calls=json.loads((p/'66.response').read_bytes())['choices'][0]['message']['tool_calls']
    assert [c['function']['name'] for c in calls]==['last_receipt','sensor_history']
    feedback={m['tool_call_id']:json.loads(m['content']) for m in ms if m['role']=='tool'}
    assert all(feedback[c['id']]['status']=='read' for c in calls)
    source=feedback[calls[1]['id']]['source']
    assert source['step']==305 and source['run']==p.name
    pack=p/'r05-frame-305.npz'
    assert source['evidence']=='sha256:'+sha256(pack.read_bytes()).hexdigest()
    photos=[z for z in ms[-1]['content'] if z['type']=='image_url']
    assert len(photos)==2
    with np.load(pack,allow_pickle=False) as z:
        for image,key in zip(photos,['agentview','robot0_eye_in_hand']):
            arr=np.asarray(Image.open(io.BytesIO(base64.b64decode(image['image_url']['url'].split(',')[1]))))
            assert np.array_equal(arr,z[key])
    print(json.dumps(dict(run=p.name,releases=records,returned_frame=source['step'],
          source_sha=source['evidence'],verified_both_images=True),indent=2))
