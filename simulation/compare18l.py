"""Paired image-only API requests with geometry; evaluator kept separate."""
from study18k import *
from track18j import frames
from paired18d import api
out=Path('../../v18l/decisions')
def build():
 out.mkdir()
 for k in ['J','J3','J4','J5']:
  for g in ['LA','LB','LC','LD','LE']+(['JB','JC'] if k in ['J4','J5'] else []):
   p=Path('runs')/read(Path('runs')/(g+'18f')/k/'run.json')['run']
   z=next(c['result'] for c in read(p/'events.json')['calls'] if c['tool']=='place_on_support')
   if z['status']!='motion_completed':continue
   _,a,_=frames(p);b,t,r=measure(p,a)
   d=out/(k+g);d.mkdir()
   req=read(base/'decisions/J_JA_0.0/2.request.json')
   c=req['messages'][0]['content']
   c[:-1]=[image(x[v]) for x in (b,a) for v in ['agentview','robot0_eye_in_hand']]
   c[-1]['text']=c[-1]['text'].split('{')[0]+json.dumps(r)
   (d/'proxy.json').write_text(json.dumps(r))
   (d/'input.json').write_text(json.dumps(req))
def run(who):
 items=[(d,m) for d in sorted(out.iterdir()) for m in [0,1]]
 random.Random(182).shuffle(items)
 for d,m in items:
  prefix=d/(who+str(m))
  result=prefix.with_suffix('.response.json')
  if result.exists():continue
  req=read(d/'input.json');r=read(d/'proxy.json')
  if m and r['status']=='estimated':
   v=np.array(r['basket_outer_half_span_xy_mm'])-abs(np.array(r['orange_patch_minus_current_basket_center_xy_mm']))
   req['messages'][0]['content'][-1]['text']+='\nDerived XY margins (outer half span minus absolute displacement, mm): '+json.dumps(v.tolist())+'. Negative = beyond that outer axis, positive = within it. This proxy does not establish containment.'
  if who=='g':
   req.update(model='gpt-6.3-astra',max_completion_tokens=req.pop('max_tokens'));req.pop('temperature')
  prefix.with_suffix('.request.json').write_text(json.dumps(req))
  t=time.monotonic()
  code,res=api('chat/completions',req) if who=='g' else (200,local(req))
  if code!=200:
   print('transport_error',prefix,code,time.monotonic()-t,flush=True)
   continue
  result.write_text(json.dumps(dict(response=res,s=time.monotonic()-t)))
  print(prefix.name,d.name,str(res['choices'][0]['message']['content'])[:40],flush=True)
if __name__=='__main__':
 if sys.argv[1]=='build':build()
 else:run(sys.argv[1])
