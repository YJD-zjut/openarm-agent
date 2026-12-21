"""Audit every repeated occurrence; preserve messages sent but not accepted."""
from pathlib import Path
import json,io,sys,hashlib,base64,os
from PIL import Image
from collections import Counter
from rua_r04a.panda_files import archive
out=Path(os.environ['R04_OUTPUT'])
total=Counter()
for arg in sys.argv[1:]:
    p=Path(arg)
    files,n,wire,_=archive(p)
    log=next(p.glob('?'*32+'.jsonl'))
    assert hashlib.sha256(log.read_bytes()).hexdigest()==files[log.name]
    events=list(map(json.loads,log.read_bytes().splitlines()))
    def keyed(kind,key):
        a=[e for e in events if e['kind']==kind]
        b={e[key]:e for e in a}
        assert len(a)==len(b)
        return b
    samples=keyed('sample','snapshot_id')
    responses=keyed('receipt','call_id')
    arrivals=keyed('delivery','wire')
    prev=[];seen={};counts=Counter()
    for i in range(1,n+1):
        w=wire(i);d=arrivals[files[f'{i}.wire']]
        tools={}
        for m in w['messages']:
            if m['role']=='tool':
                k=m['tool_call_id'];assert k not in tools
                tools[k]=json.loads(m['content'])
            if not isinstance(m['content'],list):continue
            parts=m['content']
            try:sn=json.loads(parts[0]['text'])['snapshot']
            except (KeyError,ValueError):continue
            sid=sn['snapshot_id'];s=samples[sid]
            assert sn['state_id']==s['state']['id']
            names=[]
            for j,item in enumerate(parts):
                if item['type']!='image_url':continue
                cam=parts[j-1]['text'];names.append(cam)
                raw=base64.b64decode(item['image_url']['url'].split(',')[1],validate=True)
                with Image.open(io.BytesIO(raw)) as pic:
                    assert hashlib.sha256(pic.tobytes()).hexdigest()==s['hashes'][cam]
            assert names==['agentview','robot0_eye_in_hand']
            if d['accepted_response']:seen.setdefault(sid,[]).append(i)
        assert sorted(tools)==sorted(d['receipt_ids'])
        for call in prev:
            cid=call['id']
            if cid not in responses:
                counts['no_individual_receipt']+=1
                continue
            r=responses[cid]['result']
            counts['accepted' if d['accepted_response'] else 'unaccepted']+=1
            t=tools[cid]
            b=t.get('receipt',t)
            if 'execution' in r:
                assert all(b.get(k)==r[k] for k in ('execution','status','steps') if k in r)
                if d['accepted_response']:counts['exec']+=1
            if 'world_m' in r and 'query' in r:
                assert b['world_m']==r['world_m']
                s=samples[r['query']['snapshot_id']]['state']
                assert s['id']==r['state_id'] and s['time']==r['measured_sim_s']
                if d['accepted_response']:counts['point']+=1
        reply=json.loads((p/f'{i}.response').read_bytes())
        prev=reply.get('choices',[{}])[0].get('message',{}).get('tool_calls') or []
    counts['samples']=len(samples);counts['delivered']=len(seen)
    print(p.name,dict(counts))
    total.update(counts)
    (out/(p.name+'.json')).write_text(json.dumps(dict(counts=counts,seen=seen,missing=sorted(set(samples)-set(seen)))))
print('total',dict(total))
