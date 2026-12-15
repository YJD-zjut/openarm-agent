"""Controlled simulation-only replay. No training, no agent score."""
from collect18m import task,cases
from pathlib import Path
import sys,json,hashlib
from unified10 import put
def read(p):return json.loads(p.read_text())
old=Path(sys.argv[1]);row,col=map(int,sys.argv[2:])
names=['base1','base2','local1','local2']
def source(i):
 r=old/names[i]/'a21/simulation/runs'
 p=r/read(r/'QA18f/J73/run.json')['run']
 c=read(p/'events.json')['calls']
 def args(j):
  a=c[j];msg=read(p/f"{a['i']}.response.json")['choices'][0]['message']
  return json.loads(next(t['function'] for t in msg['tool_calls'] if t['id']==a['id'])['arguments'])
 end=next(j for j,x in enumerate(c) if x['tool']=='place_on_support' and 'after' in x['result'])
 start=next(j for j,x in enumerate(c) if x['result'].get('id')==args(end)['target_id'])
 assert start+1==end and c[start]['tool']=='locate_object' and args(start)['query']=='basket' and args(start)['camera']=='agentview'
 return p,c,args,start,end
p,c,args,start,end=source(row)
_,_,aa,i,_=source(col);box=aa(i)['box']
cases['J73']=2073,cases['J'][1],0
inst=task('QA','J73');inst.setup()
s=inst.sim_class(read(p/'config.json'));ids={};events={'requests':[],'calls':[]}
def bind(ref,actual):
 for k in ['id','snapshot_id','preview_id']:
  if k in ref:ids[ref[k]]=actual[k]
 if 'fresh_snapshot' in ref:bind(ref['fresh_snapshot'],actual['fresh_snapshot'])
 for u,v in zip(ref.get('preview',{}).get('options',[]),actual.get('preview',{}).get('options',[]),strict=True):
  assert u['contact_m']==v['contact_m']
  bind(u,v)
def mapped(v):
 st=json.dumps(v)
 for x,y in ids.items():st=st.replace(x,y)
 return json.loads(st)
try:
 for j in range(end+1):
  a=mapped(args(j));r=c[j]['result'];n=c[j]['tool']
  assert j==c[j]['i'] and j<14 and c[j]['schema']
  if j==start:
   assert s.snap==a['snapshot_id'] and s.carry is not None
   a['box']=box
   for cam in ('agentview','robot0_eye_in_hand'):
    fn=args(j)['snapshot_id']+cam+'.png'
    assert (p/fn).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
  events['requests'].append(j)
  try:z=inst.call(s,n,a,events)
  except ValueError as err:z={'error':str(err)}
  events['calls'].append(dict(i=j,tool=n,args=a,result=z))
  if j<start:
   bind(r,z)
   assert mapped(r)==z or json.dumps(mapped(r),sort_keys=True)==json.dumps(z,sort_keys=True), (j,n)
  if j==start:
   if 'id' not in z:break
   ids[r['id']]=z['id']
  if j==end:assert a['target_id']==events['calls'][-2]['result']['id']
finally:
 s.close()
 put(s.run/'events.json',events)
 put(inst.slot/'run.json',dict(run=s.run.name))
trace=lambda d:(d/'evaluation/trace.jsonl').read_bytes().splitlines(True)
a,b=trace(p),trace(s.run)
assert len(b)>=104 and a[:104]==b[:104]
assert row!=col or a==b
put(Path('verified.json'),dict(row=row,col=col,box=box,start=start,turn=end,parent=p.name,run=s.run.name,sha104=hashlib.sha256(b''.join(b[:104])).hexdigest(),exact=a==b))
