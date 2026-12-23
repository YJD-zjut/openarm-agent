"""Offline S024 capture availability test. Does not run tools or physics."""
import json,sys,base64,io
from pathlib import Path
from hashlib import sha256
import numpy as np
from PIL import Image
from rua_r05.endpoint_probe import check,one,run
from r01_v2_count import count
from r04b_window import room

def build(root):
    ledger=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    check(ledger[-1]['kind']=='end','unfinished')
    raw=(root/'55.wire').read_bytes()
    check(sha256(raw).hexdigest()==one(e['wire'] for e in ledger if e['kind']=='preflight' and e['turn']==55),'wire')
    original=json.loads(raw)
    previous=one(m['content'] for m in original['messages'] if isinstance(m['content'],list))
    snapshot=json.loads(previous[0]['text'].split('Historical capture, not current. ')[1])['snapshot']
    with np.load(root/'r05-frame-225.npz') as z:
        check(int(z['step'])==225 and abs(float(z['time'])-11.25)<1e-8,'capture')
        images=[]
        for c in ('agentview','robot0_eye_in_hand'):
            b=io.BytesIO();Image.fromarray(z[c]).save(b,format='PNG')
            images.extend([dict(type='text',text=c),dict(type='image_url',image_url=dict(
                url='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()))])
        header=dict(source='recorded sensor frame',step=int(z['step']),sim_s=float(z['time']),
                    eef_world_m=z['eef'].tolist(),scope='Historical capture, not current execution state. No extra motion.')
    variants=[]
    for mode in ('repeat','recent'):
        w=json.loads(raw)
        extra=[dict(type='text',text=('Repeated historical source '+snapshot['snapshot_id']) if mode=='repeat'
              else json.dumps(header)),*(previous[1:] if mode=='repeat' else images)]
        check(sum(p['type']=='image_url' for p in extra)==2,'image count')
        w['messages'].append(dict(role='user',content=extra))
        variants.append((mode,w,count(dict(w,max_tokens=4096))))
    cap=min(room(n) for _,_,n in variants)
    rows=[]
    for mode,w,n in variants:
        w['max_tokens']=cap
        check(count(w,output_limit=cap,adaptive=True,engine_window=True)==n,'count')
        b=json.dumps(w).encode()
        rows.append((dict(tag=f'R05D{140+len(rows)}',mode=mode,prompt=n,limit=cap,sha=sha256(b).hexdigest()),b))
    return rows

if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    manifest=[r for r,w in rows]
    if len(sys.argv)==2:print(json.dumps(manifest,indent=2))
    elif len(sys.argv)==4:
        from r01_v2_agent import send_http
        check(manifest==json.loads(Path(sys.argv[2]).read_bytes()),'manifest')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('root [manifest output]')
