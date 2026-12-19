"""R03-G2 opt-in Panda. Same worker permissions, single writer, no evaluator channel."""
from copy import deepcopy
import json
from r03g_delegate import Sweep
from r01_v2_count import count
from harness01.context import compact
from r03d_support import validate

WINDOW=32768

def fit(n,preferred=4096):
    if not 0<n<WINDOW:raise ValueError('context exhausted')
    return min(preferred,WINDOW-n)

def tools_for(items):
    out=deepcopy(items)
    for t in out:
        f=t['function']
        p=f['parameters']
        k=f['name']
        if k=='recall':
            f['description']='Read historical text by index. A successful detail TOOL receipt index also retrieves its original image. Historical only, never current authorization.'
        if k=='lower_until_support':
            o=next(x['function'] for x in out if x['function']['name']=='move')
            p['properties']['orientation']=deepcopy(o['parameters']['properties']['orientation'])
            p['required']=['xyz_m']
            f['description']+=' Omit rotation to preserve current tool orientation, or specify yaw_world_rad or orientation as for move.'
        if k=='workspace':
            f['description']=f['description'].replace('latest image delivered','all observed frames delivered')
        if k=='follow_plan':
            f['description']=f['description'].replace('Assumes contents of initial box move together.', 'No ownership inferred from box; observed load may itself cause a warning.')
            f['description']+=' OSC tracks goals, not exact predicted joints. Carry is a screened direct goal, not obstacle avoidance.'
    return out

class Session(Sweep):
    g2=True

    def __init__(self,*args,**kw):
        self.program_frames=[]
        super().__init__(*args,**kw)

    @property
    def model_tools(self):
        return tools_for(super().model_tools)

    def current(self):
        x=super().current()
        if 'contact_invalid' in self.arm.data:
            x['contact_checks']=dict(empty=None,supported=None,opposed_recent=None)
            x['contact_validity']=dict(current='unknown',**json.loads(str(self.arm.data['contact_invalid'])))
            x['locked']=True
        return x

    def indexed(self,w):
        ids={c['id'] for m in self.history for c in m.get('tool_calls') or [] if c['function']['name']=='detail'}
        refs={i:m['tool_call_id'] for i,m in enumerate(self.history)
              if m['role']=='tool' and m.get('tool_call_id') in ids and json.loads(m['content']).get('status')=='read'}
        if refs:
            w['messages'][0]['content']+=' Historical detail receipt indices for recall(index): '+json.dumps(refs)
        return w

    def prepare_context(self,payload,spent):
        # Choose the least lossy representation by the actual multimodal template.
        # Pass no spend-based signal to the historical projection chain.
        self.project=False
        w=self.indexed(super().prepare_context(payload,spent))
        n=count(compact(w))
        orig=n
        if n+payload['max_tokens']>WINDOW and any(m['role']=='assistant' for m in payload['messages']):
            self.project=True
            short=self.indexed(super().prepare_context(payload,spent))
            size=count(compact(short))
            if size<n:
                w,n=short,size
        self.event('capacity_choice',full=orig,selected=n,compressed=n<orig,window=WINDOW,spent_prior=spent)
        return dict(w,max_tokens=fit(n,payload['max_tokens']))

    def prepare_motion(self,name,args,state):
        if name=='lower_until_support':
            if not isinstance(args,dict) or set(args)-{'xyz_m','orientation','yaw_world_rad','motion_criteria'}:
                raise ValueError('world descent only')
            a=dict(args,frame='world')
            if 'orientation' not in a and 'yaw_world_rad' not in a:
                a['orientation']=dict(quat_xyzw=state['quat'])
            target,cmd,n=super().prepare_motion('move',a,state)
            cmd=dict(cmd,until_support=True)
            validate(cmd,state,state['contact_checks'],1)
            return dict(target,until_support=True),cmd,n
        return super().prepare_motion(name,args,state)

    def actor(self,cid,name,a):
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=a,source=self.source if not parent else 'delegated')
        self.active_id=cid
        try:
            r=super().actor(cid,name,a)
            self.event('g2_result',cid=cid,parent=parent,status=r['status'],execution=r.get('execution'))
            return r
        finally:self.active_id=parent
