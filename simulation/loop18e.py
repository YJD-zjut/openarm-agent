"""Post-hoc D2 terminal opportunity: no model; unchanged physical limits."""
from trial18c import *
from route17c import Auto
from stats17b import R,read
from scipy.ndimage import distance_transform_edt, binary_closing
import numpy as np,sys
def region(d):
    z=d['agentview_z'];T=d['agentview_T'];K=d['agentview_K']
    y,x=np.indices(z.shape)
    pts=np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],2)@T[:3,:3].T+T[:3,3]
    surf=float(d['surface'])
    ok=np.isfinite(pts).all(2)&(z>0)&(abs(pts[:,:,2]-surf)<.003)
    grid=np.zeros((401,401),bool)
    ij=np.rint(pts[ok,:2]*200).astype(int)+200
    grid[tuple(ij[((ij>0)&(ij<400)).all(1)].T)]=True
    dist=distance_transform_edt(binary_closing(grid,iterations=1))
    pos=np.array(np.unravel_index(dist.argmax(),grid.shape))
    if dist.max()<16:raise ValueError('insufficient visible clearance')
    if dist.max()>=16:
        cells=np.argwhere(dist>=16)
        pos=cells[np.linalg.norm((cells-200)/200-d["eef"][:2],axis=1).argmin()]
    return dict(center_xy_m=((pos-200)/200).tolist(),high_m=surf,visible_radius_m=float(dist[tuple(pos)]/200),uncertainty='visible plane only, support and reach not guaranteed')
from paired18d import api
from agent import local
from copy import deepcopy
class Table(Planned):
    def begin(self,s,h,e):
        self.sim=s
        return h
    def call(self,s,n,a,e):
        z=super().call(s,n,a,e)
        if n=='get_robot_snapshot' and s.carry is not None:
            try:r=region(s.data)
            except ValueError:return z
            r['id']='surface_'+s.snap[:12]
            s.items[r['id']]=(np.array(r['center_xy_m']),r['high_m'],[])
            z['additional_visible_table_region']=r
        return z
def cloud(task,d,i):
    p=task.sim.run
    x=deepcopy(d)
    for m in x['messages']:m.pop('reasoning_content',None)
    x.update(model='gpt-6.3-astra',max_completion_tokens=x.pop('max_tokens'))
    x.pop('temperature')
    (p/f'{i}.sent.json').write_text(json.dumps(x))
    status,out=api('chat/completions',x)
    (p/f'{i}.received.json').write_text(json.dumps([status,out]))
    if status!=200 or not isinstance(out,dict) or not out.get('choices'):return {'error':str(status)}
    return out
class Replay:
    def __init__(self,p,end):
        self.p=p;self.end=end;self.i=0
    def __call__(self,d):
        i=self.i;self.i+=1
        if i==self.end+1:return cloud(self.task,d,i)
        if i>self.end:return local(d)
        old=read(self.p/f'{i}.request.json')['messages']
        ids={}
        for l,r in zip(old,d['messages'],strict=True):
            if l['role']!='tool':continue
            x,y=json.loads(l['content']),json.loads(r['content'])
            for k in ('snapshot_id','id'):
                if k in x:ids[x[k]]=y[k]
            if "additional_visible_table_region" in x:ids[x["additional_visible_table_region"]["id"]]=y["additional_visible_table_region"]["id"]
            for u,v in zip(x.get('options',[]),y.get('options',[]),strict=True):
                ids[u['preview_id']]=v['preview_id']
        out=read(self.p/f'{i}.response.json')
        out.pop('usage',None);out['origin']='forced_prefix'
        for c in out['choices'][0]['message'].get('tool_calls',[]):
            f=c['function']
            for a,b in ids.items():f['arguments']=f['arguments'].replace(a,b)
        return out

def trial(mode,i):
    root=R/(mode+'18e');root.mkdir(exist_ok=True)
    key=f'D{i}'
    text=TASKS['D'].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
    task=Table(root,key,dict(initial=0,fixture14=1800+i),text,None)
    model=local
    if mode=='G':
        def model(d):return cloud(task,d,sum(m['role']=='assistant' for m in d['messages']))
    if mode=='H':
        p=R/read(R/'Q18e'/key/'run.json')['run']
        e=read(p/'events.json')
        stop=min([3]+[c['i'] for c in e['calls'] if c['tool']=='execute_grasp_attempt'])
        if len(e['requests'])<=stop+1:return
        model=Replay(p,stop);model.task=task
        step=max([10]+[c['result']['after']['steps'] for c in e['calls'] if c['i']<=stop and 'after' in c['result']])
        (task.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=stop+1,step=step)))
    run(key,model=model,experiment=task)
if __name__=='__main__':
    for i in sys.argv[2:]:trial(sys.argv[1],int(i))
