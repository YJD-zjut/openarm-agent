"""Original input provenance and memory observations, no requests."""
import json,os,hashlib
from pathlib import Path
from collections import Counter
root=Path.home()/'evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4'
out=Path(os.environ['R04_OUTPUT'])
service=out.parent/'M05-POST17/vlm-server/service'
read=lambda p:json.loads(p.read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
data={}
for i in (41,42):
    q=read(root/f'{i}.request.json')
    r=read(root/f'{i}.response.json')
    rid=r['client_request_id']
    wire=service/(rid+'.wire.json')
    assert read(wire)==dict(q,client_request_id=rid)
    assert read(service/(rid+'.response.json'))=={k:v for k,v in r.items() if k!='delivery'}
    events=service/'requests'/rid
    load=lambda name:[json.loads(x) for x in (events/name).read_text().splitlines()]
    ev=load('events.jsonl')
    assert all(x['identity']['request_id']==rid for x in ev)
    images=[p['image_url']['url'] for m in q['messages'] if isinstance(m['content'],list) for p in m['content'] if p['type']=='image_url']
    if i==41:prior=q
    else:
        assert prior['messages']==q['messages'][:len(prior['messages'])]
        assert {**q,'messages':prior['messages']}==prior
    data[i]=dict(id=rid,wire_sha=sha(wire.read_bytes()),images=len(images),messages=len(q['messages']),
          template_sha=sha(r['template'].encode()) if 'template' in r else None,
          backend=r.get('attention_backend'),usage=r.get('usage'),phase=ev[-1]['phase'],
          prefill=next(x['prompt_tokens'] for x in ev if x['phase']=='prefill_started'),
          resources=load('resources.jsonl'))
    print(i,len(images),data[i]['prefill'],ev[-1]['phase'])
(out/'audit.json').write_text(json.dumps(data,indent=2))
