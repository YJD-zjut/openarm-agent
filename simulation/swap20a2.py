"""Offline-only first-grasp alternatives. No model calls or evaluation access."""
from fork19d import *
assert Path.cwd().parent.name=='a20'
k=sys.argv[1]
cases[k]=2000+int(k[1:]),cases['P'][1],0
p=R/read(R/'QA18f'/k/'run.json')['run']
old=read(p/'events.json')['calls']
end=next((i for i,c in enumerate(old) if c['tool']=='execute_grasp_attempt' and 'after' in c['result']),None)
if end is None:sys.exit()
assert old[end]['result']['before']['steps']==10
def arg(i):
 c=old[i]
 j=sum(q['i']==c['i'] for q in old[:i])
 return json.loads(read(p/f"{c['i']}.response.json")['choices'][0]['message']['tool_calls'][j]['function']['arguments'])
pick=arg(end)['preview_id']
groups=[c['result'].get('preview',c['result']).get('options',[]) for c in old[:end]]
opts=next(g for g in groups[::-1] if any(u['preview_id']==pick for u in g))
donor=k
rank=next(i for i,u in enumerate(opts) if u['preview_id']==pick)
k={'P21':'P22','P22':'P21'}[donor]
cases[k]=2000+int(k[1:]),cases['P'][1],0
parent=R/read(R/'QA18f'/k/'run.json')['run']
mode='YZ'
inst=task(mode,k)
inst.setup()
s=inst.sim_class(read(parent/'config.json'))
ids={}
events={'requests':[], 'calls':[]}
try:
 for i,c in enumerate(old[:end+1]):
    events['requests'].append(i)
    ref=c['result']
    fn=read(p/f'{c["i"]}.response.json')['choices'][0]['message']['tool_calls'][sum(q['i']==c['i'] for q in old[:i])]['function']
    args=fn['arguments']
    for x,y in ids.items():args=args.replace(x,y)
    a=json.loads(args)
    name=fn['name']
    assert name==c['tool']
    if i==end:assert a['preview_id']==ids[pick]
    z=inst.call(s,name,a,events)
    if i<end:
        for field in ['id','snapshot_id']:
            if field in ref:ids[ref[field]]=z[field]
        for u,v in zip(ref.get('preview',c['result']).get('options',[]),z.get('preview',z).get('options',[])):

            ids[u['preview_id']]=v['preview_id']
    events['calls'].append(dict(i=c['i'],tool=name,args=a,result=z))
finally:
 s.close()
 put(s.run/'events.json',events)
 put(inst.slot/'run.json',dict(run=s.run.name))
 put(inst.slot/'fork.json',dict(parent=parent.name,step=10,donor=p.name,rank=rank))
