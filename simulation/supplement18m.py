"""Post-hoc P5: replace localization only; resume unchanged Qwen4."""
from fork18m import *
from paired18d import api
from copy import deepcopy
k='P5'
p=R/read(R/'MA18f'/k/'run.json')['run']
d=read(p/'1.request.json')
x=deepcopy(d)
for m in x['messages']:m.pop('reasoning_content',None)
x.update(model='gpt-6.3-astra',max_completion_tokens=x.pop('max_tokens'));x.pop('temperature')
out=M/'draws'/'teacher';out.mkdir()
(out/'request.json').write_text(json.dumps(x))
t=time.monotonic();code,r=api('chat/completions',x)
(out/'response.json').write_text(json.dumps(dict(status=code,response=r,seconds=time.monotonic()-t)))
print(code,box(r,d),flush=True)
assert code==200 and box(r,d)
inst=task('MC',k)
(inst.slot/'fork.json').write_text(json.dumps(dict(parent=p.name,choice="teacher")))
def actor(req):
 i=sum(m['role']=='assistant' for m in req['messages'])
 if i>=2:return local(req)
 r=deepcopy(read(out/"response.json")["response"]) if i else read(p/'0.response.json')
 if i:
  old,new=[json.loads(x['messages'][3]['content'])['snapshot_id'] for x in (d,req)]
  assert json.loads(json.dumps(req).replace(new,old))==d
  r=json.loads(json.dumps(r).replace(old,new))
 r.pop('usage',None);r['origin']='sampled' if i else 'reset_prefix'
 return r
run(k,model=actor,experiment=inst)
