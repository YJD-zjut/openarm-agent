"""Post-hoc engineering fork; no inference. Same table return command, alternate Z only."""
from route18j import Raised
from resume18n import *
class Return(Raised):
 def grasp(self,key):
  self.pick_height=float(self.plans[key][0][2]-self.data['surface'])
  return super().grasp(key)
 def path(self,key):
  x,q,u,v=super().path(key)
  if key.startswith('surface_'):
   x[2]=max(x[2],self.items[key][1]+self.pick_height)
   self.guard(v+[x+u,x,x+u])
  return x,q,u,v
def test(key,n):
 p=src(key);k=key[2:];old=read(p/'events.json')['calls']
 end=next(c['i'] for c in old if c['tool']=='execute_grasp_attempt')
 assert all(i==c['i'] for i,c in enumerate(old[:end+1]))
 review=(N/(key+('q' if n==1 else 'g')+'.txt')).read_text() if n!=3 else None
 class Live(Higher):
  sim_class=Return
  def call(self,s,name,a,e):
   i=len(e['requests'])-1
   if i>end:return super().call(s,name,a,e)
   assert old[i]['tool']==name
   if name=='locate_object':
    oid=old[i]['result']['id'];row=read(p/(oid+'.json'));source=row['source']
    rev=s.snap+a['camera']
    assert (p/(source['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
    token=uid();source.update(snapshot_id=s.snap,revision=rev);row['id']=token
    (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
    put(s.run/(token+'.json'),row)
    s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
   z=super().call(s,name,a,e)
   ref=old[i]['result']
   for x,y in [(ref,z),(ref.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
    for field in ['id','snapshot_id']:
     if field in x:ids[x[field]]=y[field]
    for u,v in zip(x.get('preview',{}).get('options',[]),y.get('preview',{}).get('options',[]),strict=True):
     assert u['contact_m']==v['contact_m']
     ids[u['preview_id']]=v['preview_id']
   if i==end:
    for cam in self.cameras:
     assert (p/(ref['fresh_snapshot']['snapshot_id']+cam+'.png')).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
    assert ref['after']==z['after']
    self.checked=True
    if review:z['independent_visual_review']={'held_item_matches_requested_target':review,'source':'fallible second reading of before/after camera pairs, not ground truth'}
   return z
 inst=Live('NX'+str(n)+key[:2],k);ids={}
 inst.system=read(p/'0.request.json')['messages'][0]['content']
 put(inst.slot/'fork.json',dict(parent=p.name,turn=end,step=old[end]['result']['after']['steps'],review=review))
 def model(d):
  i=sum(x['role']=='assistant' for x in d['messages'])
  if i>end+1:return dict(error="engineering_end")
  if i>end:
   assert inst.checked
   assert i==end+1
   source=R/read(R/('N'+str(n)+key[:2]+'18f')/k/'run.json')['run']
   r=read(source/f'{i}.response.json')
   orig=read(source/f'{i}.request.json')
   def snap(req):
    return json.loads(next(m['content'] for m in reversed(req['messages']) if m['role']=='tool'))['fresh_snapshot']
   u,v=snap(orig),snap(d)
   a,b=u['additional_visible_table_region'],v['additional_visible_table_region']
   assert a['center_xy_m']==b['center_xy_m']
   c=r['choices'][0]['message']['tool_calls'][0]['function']
   assert c['name']=='place_on_support' and json.loads(c['arguments'])['target_id']==a['id']
   c['arguments']=c['arguments'].replace(a['id'],b['id']).replace(u['snapshot_id'],v['snapshot_id'])
   r.pop('usage',None);r['origin']='engineering'
   return r
  r=read(p/f'{i}.response.json');r.pop('usage',None);r['origin']='fixed'
  for c in r['choices'][0]['message']['tool_calls']:
   for x,y in ids.items():c['function']['arguments']=c['function']['arguments'].replace(x,y)
  return r
 run(k,model=model,experiment=inst)
 assert inst.checked
 print('END',key,n,read(inst.sim.run/'events.json')['termination'],flush=True)

if __name__=='__main__':test('MBP5',3)
