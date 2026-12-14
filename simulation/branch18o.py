"""Replay OA to one observation boundary; advice from isolated visual request."""
from review18n import ask,messages,read,local
from recover18h import uid,put,Image,np
from cross18o import *
import base64
def resume(k,mode):
 p=R/read(R/'OA18f'/k/'run.json')['run']
 old=read(p/'events.json')['calls']
 pre=mode=='OB'
 node=next((c for c in old if (c['tool']=='locate_object' and c['result'].get('preview',{}).get('options'))),None) if pre else next((c for c in old if c['tool']=='execute_grasp_attempt' and 'fresh_snapshot' in c['result']),None)
 if not node:
  print('unavailable',k,mode,flush=True);return
 end=node['i'];assert all(i==c['i'] for i,c in enumerate(old[:end+1]))
 target=targets[k[0]].replace('_',' ')
 if pre:
  args=json.loads(next(c['function']['arguments'] for c in read(p/f'{end}.response.json')['choices'][0]['message']['tool_calls'] if c['id']==node['id']))
  f=p/(args['snapshot_id']+args['camera']+'.png')
  prompt=f"Does the object in the proposed box {args['box']} (left, top, right, bottom in 0-1000 image coordinates) match the requested {target}? Use visual evidence. Return exactly match, mismatch or uncertain."
  msgs=[dict(role='user',content=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode())),dict(type='text',text=prompt)])]
 else:msgs=messages(p,target)
 req=dict(model='qwen4',messages=msgs,max_tokens=1024,reasoning_effort='low',temperature=0)
 r=ask(req,O/(mode+k),False)
 words=(r['choices'][0]['message'].get('content') or '').strip().splitlines()
 review=words[-1] if words and words[-1] in ['match','mismatch','uncertain'] else 'invalid'
 print(k,mode,review,flush=True)
 class Live(Higher):
  checked=False
  def call(self,s,name,a,e):
   i=len(e['requests'])-1
   if i>end:return super().call(s,name,a,e)
   assert old[i]['tool']==name
   ref=old[i]['result']
   if name=='locate_object' and 'id' in ref:
    oid=ref['id'];row=read(p/(oid+'.json'));source=row['source']
    rev=s.snap+a['camera']
    assert (p/(source['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
    token=uid();source.update(snapshot_id=s.snap,revision=rev);row['id']=token
    (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
    put(s.run/(token+'.json'),row)
    s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
   z=super().call(s,name,a,e)
   for x,y in [(ref,z),(ref.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
    for field in ['id','snapshot_id']:
     if field in x:ids[x[field]]=y[field]
    for u,v in zip(x.get('preview',{}).get('options',[]),y.get('preview',{}).get('options',[]),strict=True):
     assert u['contact_m']==v['contact_m']
     ids[u['preview_id']]=v['preview_id']
   if 'error' in ref:assert ref['error']==z['error']
   if i==end:
    for cam in self.cameras:
     sid=args['snapshot_id'] if pre else ref['fresh_snapshot']['snapshot_id']
     assert (p/(sid+cam+'.png')).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
    self.checked=True
    z['independent_visual_review']={'proposed_region_matches_requested_target' if pre else 'held_item_matches_requested_target':review,'source':'fallible visual estimate, not ground truth'}
   return z
 inst=Live(mode,k);ids={}
 inst.system=read(p/'0.request.json')['messages'][0]['content']
 put(inst.slot/'fork.json',dict(parent=p.name,turn=end,step=old[0]['result']['steps'] if pre else node['result']['after']['steps'],review=review))
 def model(d):
  i=sum(x['role']=='assistant' for x in d['messages'])
  if i>end:
   assert inst.checked
   return local(d)
  out=read(p/f'{i}.response.json');out.pop('usage',None);out['origin']='fixed'
  for c in out['choices'][0]['message']['tool_calls']:
   for x,y in ids.items():c['function']['arguments']=c['function']['arguments'].replace(x,y)
  return out
 run(k,model=model,experiment=inst)
 assert inst.checked
 print('END',k,mode,read(inst.sim.run/'events.json')['termination'],flush=True)
if __name__=='__main__':
 for pair in sys.argv[1:]:resume(pair[2:],pair[:2])
