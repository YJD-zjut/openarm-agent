"""Duplicate first observation, draw from same request. Fresh actor after selection."""
from collect18m import *
from agent import local
from study import validate
R=Path('runs')
def read(p):return json.loads(p.read_text())
def box(r,d):
 try:
  c,=r['choices'][0]['message']['tool_calls']
  f=c['function'];assert f['name']=='locate_object'
  a=json.loads(f['arguments'])
  validate(a,next(x['function']['parameters'] for x in d['tools'] if x['function']['name']==f['name']))
  assert a['snapshot_id']==json.loads(d['messages'][3]['content'])['snapshot_id']
  return a['camera'],a['box']
 except Exception:return None
def fork(k):
 p=R/read(R/'MA18f'/k/'run.json')['run']
 d=read(p/'1.request.json');orig=box(read(p/'1.response.json'),d)
 assert orig
 out=M/'draws'/k;out.mkdir(parents=True)
 chosen=None
 for i in (1,2):
  t=time.monotonic();r=local(d);b=box(r,d)
  (out/f'{i}.json').write_text(json.dumps(dict(response=r,seconds=time.monotonic()-t,box=b)))
  print(k,orig,i,b,flush=True)
  if chosen is None and b and b!=orig:chosen=i
 if chosen is None:return
 inst=task('MB',k)
 (inst.slot/'fork.json').write_text(json.dumps(dict(parent=p.name,choice=chosen)))
 def actor(req):
  i=sum(m['role']=='assistant' for m in req['messages'])
  if i>=2:return local(req)
  r=read(out/f'{chosen}.json')['response'] if i else read(p/'0.response.json')
  if i:
   old,new=[json.loads(x['messages'][3]['content'])['snapshot_id'] for x in (d,req)]
   assert json.loads(json.dumps(req).replace(new,old))==d
   r=json.loads(json.dumps(r).replace(old,new))
  r.pop('usage',None);r['origin']='sampled' if i else 'reset_prefix'
  return r
 run(k,model=actor,experiment=inst)
if __name__=='__main__':
 for k in sys.argv[1:]:fork(k)
