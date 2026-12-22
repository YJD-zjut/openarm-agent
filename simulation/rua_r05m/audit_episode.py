"""Post hoc only: compare robot client, service wire, token journal and delivered RGB."""
from pathlib import Path
import json,hashlib,base64,io,os,sys,tarfile
from PIL import Image
out=Path(os.environ['R04_OUTPUT']);p=Path(sys.argv[1]);server=Path(sys.argv[2])
load=lambda p:json.loads(p.read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
wires={load(f)['client_request_id']:f for f in (server/'service').glob('*.wire.json')}
rows=[];delivered={};mentioned={}
for f in sorted(p.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0])):
 i=int(f.name.split('.')[0]);q=load(f);r=load(p/f'{i}.response.json');rid=r['client_request_id'];raw=wires[rid]
 assert load(raw)==dict(q,client_request_id=rid)
 assert load(raw.with_name(rid+'.response.json'))=={k:v for k,v in r.items() if k!='delivery'}
 assert r['delivery']=='reply_received'
 events=list(map(json.loads,(server/'service/requests'/rid/'events.jsonl').read_text().splitlines()))
 assert events[-1]['phase'] in ('completed','failed') and all(e['identity']['request_id']==rid for e in events)
 ids=[]
 tokenfile=server/'service/requests'/rid/'tokens.jsonl'
 for e in map(json.loads,tokenfile.read_text().splitlines() if tokenfile.exists() else []):
  assert e['partial'] and e['start']==len(ids);ids+=e['token_ids']
 if r.get('error'):
  assert events[-1]['phase']=='failed' and r.get('generation_complete') is False
  assert r.get('usage') is None and not r.get('choices')
 else:
  assert events[-1]['phase']=='completed'
  assert ids==r['token_ids'] and len(ids)==r['usage']['completion_tokens']
 rows.append(dict(turn=i,request_id=rid,usage=r.get('usage'),phase=events[-1]['phase'],
                  error=r.get('error'),reason=r.get('reason'),partial_tokens_observed=len(ids)))
 for m in q['messages']:
  if isinstance(m['content'],list):
   for z in m['content']:
    if z.get('type')=='image_url':
     image=Image.open(io.BytesIO(base64.b64decode(z['image_url']['url'].split(',')[1]))).convert('RGB')
     delivered.setdefault(sha(image.tobytes()),i)
subset=[]
for f in p.glob('*.body.json'):
 body=load(f)['measurement'];sid=body['state_id'];t=body['time_s']
 if not 1<=t<=5:continue
 for cam in ['d415','d435']:
  image=Image.open(p/(sid+cam+'.png')).convert('RGB')
  first=next((i for i in range(len(rows)) if sid in (p/f'{i}.request.json').read_text()),None)
  subset.append(dict(snapshot_id=sid,camera=cam,sample_sim_s=t,first_mentioned_turn=first,first_image_turn=delivered.get(sha(image.tobytes()))))
result=dict(run=p.name,requests=rows,known_tokens=sum(r['usage']['total_tokens']for r in rows if r['usage'] is not None),
            usage_unknown_requests=[r['request_id'] for r in rows if r['usage'] is None],
            existing_window_frames=subset,events=load(p/'events.json')['termination'])
(out/'audit.json').write_text(json.dumps(result,indent=2));print('matched',len(rows),'known tokens',result['known_tokens'],'usage unknown',len(result['usage_unknown_requests']),'window',subset)
with tarfile.open(out/'raw.tar.xz','x:xz',preset=3) as t,(out/'index.tsv').open('x') as index:
 for f in sorted(p.rglob('*')):
  if not f.is_file():continue
  print(sha(f.read_bytes()),f.stat().st_size,str(f.relative_to(p)),sep='\t',file=index)
  if f.suffix in ('.json','.jsonl','.png') or f.name=='physics.npz':t.add(f,arcname='runs/'+p.name+'/'+str(f.relative_to(p)))
