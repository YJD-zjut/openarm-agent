"""Replay tool prefix only. Rebind handles; never read evaluation state."""
from trial18c import *
from agent import local
from stats17b import R,read

class Check(Planned):
    def call(self,s,n,a,e):
        z=super().call(s,n,a,e)
        if n=='execute_grasp_attempt' and z.get('status')=='motion_completed':
            z['question']='当前证据能否判断所持物是否符合任务目标？任务不需要完整类别名称时无需给出名称。'
        return z

class Replay:
    def __init__(self,p,end):
        self.p=p;self.end=end;self.i=0
    def __call__(self,d):
        i=self.i;self.i+=1
        if i>self.end:return local(d)
        old=read(self.p/f'{i}.request.json')['messages']
        ids={}
        for l,r in zip(old,d['messages'],strict=True):
            if l['role']!='tool':continue
            x,y=json.loads(l['content']),json.loads(r['content'])
            for k in ('snapshot_id','id'):
                if k in x:ids[x[k]]=y[k]
            for u,v in zip(x.get('options',[]),y.get('options',[]),strict=True):
                ids[u['preview_id']]=v['preview_id']
        out=read(self.p/f'{i}.response.json')
        out.pop('usage',None);out['origin']='forced_prefix'
        for c in out['choices'][0]['message'].get('tool_calls',[]):
            f=c['function']
            for a,b in ids.items():f['arguments']=f['arguments'].replace(a,b)
        return out

root=R/'B18c';root.mkdir()
for i in [1,0,2]:
    key=f'D{i}'
    p=R/read(R/'A18c'/key/'run.json')['run']
    ev=read(p/'events.json')
    c=next((x for x in ev['calls'] if x['tool']=='execute_grasp_attempt' and 'after' in x['result']),None)
    if not c or c['result']['status']!='motion_completed' or c['i']+1>=len(ev['requests']):continue
    task=Check(root,key,dict(initial=0,fixture14=1800+i),read(p/'0.request.json')['messages'][1]['content'],None)
    (task.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=c['i']+1,step=c['result']['after']['steps'])))
    try:run(key,model=Replay(p,c['i']),experiment=task)
    except Exception:
        (root/(key+'.failure')).write_text(traceback.format_exc());traceback.print_exc()
