"""Emit answer-free evidence review inputs and separate private links. No training labels."""
import sys,json,hashlib,base64
from pathlib import Path as P
def emit(rows):
 seen={}
 for r in rows:
  assert r['split']=='dev' and not r['training_allowed']
  for mode in ('low','none'):
   a=r[mode];f=a['first']
   if not f:continue
   for stage in ('ground','action'):
    ref=f[stage];p=P(ref['path']);raw=p.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==ref['sha']
    req=json.loads(raw)
    assert req['reasoning_effort']==mode and req['model']=='qwen4'
    tools=req['tools'];messages=req['messages']
    images=[]
    for msg in messages:
     msg.pop('reasoning_content',None)
     if isinstance(msg.get('content'),list):
      for v in msg['content']:
       if v.get('type')=='image_url':
        url=v['image_url']['url']
        assert url.startswith('data:image/')
        images.append(hashlib.sha256(base64.b64decode(url.split(',',1)[1],validate=True)).hexdigest())
    assert images
    rid=ref['sha']
    item=dict(id=rid,messages=messages,tools=tools)
    seen[rid]=(item,dict(id=rid,stage=stage,key=r['key'],run=a['run'],mode=mode,images=images,
        split=r['split'],response_sha=ref['response'],allowed=False,review='pending'))
 for rid in sorted(seen):yield seen[rid]
if __name__=='__main__':
 out=P(sys.argv[2]);out.mkdir()
 with (out/'prompts.jsonl').open('w') as f,(out/'private.jsonl').open('w') as g:
  for item,meta in emit(map(json.loads,P(sys.argv[1]).read_text().splitlines())):
   print(json.dumps(item,ensure_ascii=False),file=f)
   print(json.dumps(meta),file=g)
