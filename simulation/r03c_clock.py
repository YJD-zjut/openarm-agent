"""Same in-motion frame and task in all modes. One authorized writer."""
from r03b_clock import read,request,tools,SYSTEM,TASK,message,clear
from r03c import Body,Workspace,pins,sys,json
from r02_loop import trial
import numpy as np

class Timed(Workspace):
    def actor(self,cid,name,a):
        if self.source=='deterministic' and cid.startswith('idle'):
            if name!='gripper' or a!=dict(command='open'):raise ValueError('invalid wait')
            name='maintain_pose'
            a=dict(reference='last_target',steps=12)
        return super().actor(cid,name,a)

def reader(run):
    info=read(run)
    with np.load(run/'tap.npz') as tap:image=message(tap)
    w=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=1024,
           messages=[dict(role='system',content=SYSTEM+' The authorized program moves in four segments ending at the stated target.'),
                     dict(role='user',content=TASK),image],tools=[tools[i] for i in (0,2,3)])
    return request(run,w,info,1,0)

def prefix(s):
    clear(s)
    r=s.actor('prefix','workspace',dict(key='path',code="""p=call('preview_move',frame='world',xyz_m=[.076,-.09,.20],yaw_world_rad=0)
if p['prediction']['peak']['palm']==0 and p['prediction']['peak']['finger']==0:
    result=call('follow_plan',ref=p['ref'],segments=4)['status']"""))
    if r['status']!='read' or r['output'].get('result')!='motion_completed':
        raise RuntimeError('prefix incomplete')
    clear(s)
    return dict(status=r['output']['result'])

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('D0','D1','D2'):raise ValueError(mode)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r03=True,r02_hand=True,r02_clock=mode))
    try:
        s=Timed(b,'plan')
        try:trial(s,mode,prefix=prefix,reader=reader)
        finally:s.close()
    finally:b.close()
