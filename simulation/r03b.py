"""R03-B isolated, serial simulated single writer only."""
import hashlib,json,sys,time
from r03_compact import Compact
from r03_agent import Body,pins,trial,TASK,evaluate,tool
from r03_context import shrink
import copy
from r01_session import CAMS

def signature(state,data):
    h=hashlib.sha256(json.dumps(state,sort_keys=True,allow_nan=False).encode())
    for k in ['arm_q','jaw']+[c+t for c in CAMS for t in ('','_z','_T','_K')]:
        v=data[k]
        h.update(str((k,v.dtype,v.shape)).encode())
        h.update(v.tobytes())
    return h.hexdigest()

class Bound(Compact):
    def __init__(self,b,variant):
        super().__init__(b,'S5')
        self.variant=variant
        self.plans={}
        self.bindings={}
    def bind_plan(self,key,state):
        self.bindings[key]=signature(state,self.arm.data)
    def check_binding(self,rec,state,old):
        snap=self.snapshot
        ok=bool(snap and state['status']=='confirmed' and not state['locked']
                and state['id']==rec['state']==snap['state_id']
                and (old or rec['args']['frame']!='snapshot_tcp')
                and self.bindings[rec['ref']]==signature(state,self.arm.data))
        self.event('dependency_check',ref=rec['ref'],old=old,new=ok,snapshot=snap and snap['snapshot_id'])
        return ok

    trial_tokens=320000
    diagnostic=None

    def isolate(self,r):
        if not self.diagnostic:
            self.readonly=True
            self.diagnostic=dict(receipt=r,physical_stop="not established",available="Only read recorded feedback or earlier images, or finish. Never infer zero motion from unknown. No further commands.")
            self.event('isolated',**self.diagnostic)
        return self.diagnostic if r is self.diagnostic["receipt"] else r

    @property
    def model_tools(self):
        opts=[tool('past_view','Read historical dual images and body at original time by message index, never current authorization.',dict(index=dict(type='integer')),['index'])]
        if self.diagnostic:
            return opts+[tool('last_receipt','Read recorded dispatch and status, not a live measurement.',{},[])]
        return super().model_tools+opts

    def prepare_context(self,payload,spent):
        self.history=copy.deepcopy(payload['messages'])
        views=[i for i,m in enumerate(self.history) if self.camera_pair(m)]
        project=getattr(self,"project",spent>=40000)
        messages=shrink(self.history) if project else list(self.history)
        messages[0]=dict(messages[0],content=messages[0]['content']+' Historical dual view indices: '+str(views))
        self.event('references',spent=spent,views=views,compressed=project)
        return dict(payload,messages=messages)

    @staticmethod
    def camera_pair(m):
        c=m.get('content')
        return isinstance(c,list) and sum(z['type']=='image_url' for z in c)==2 and c[0].get('text','').startswith('{"snapshot":')

    def actor(self,cid,name,a):
        if not self.diagnostic and name!='past_view':
            return super().actor(cid,name,a)
        if not cid or cid in self.seen or self.log.inflight:raise RuntimeError('invalid read')
        self.seen.add(cid)
        intent=dict(name=name,args=a,call_id=cid)
        if self.diagnostic and self.unknown and self.log.obs is None and self.log.locked:
            # No current observation after unknown. Archive access must never
            # create a pending physical decision or synthesize a fresh sample.
            self.event('archive_request',source=self.source,intent=intent,
                       execution=self.diagnostic['receipt'].get('execution'),
                       components=copy.deepcopy(self.diagnostic['receipt'].get('components',[])))
        else:
            self.log.decide(self.log.obs,self.source,intent)
        i=a.get('index')
        if name=='last_receipt' and not a and self.diagnostic:
            r=dict(status='read',historical=True,record=self.diagnostic)
        elif name=='past_view' and set(a)=={'index'} and type(i)==int and 0<=i<len(self.history) and self.camera_pair(self.history[i]):
            self.extra=copy.deepcopy(self.history[i])
            self.extra['content'][0]['text']='Historical only. '+self.extra['content'][0]['text']
            r=dict(status='read',historical=True,index=i)
        else:r=dict(status='not_started',reason='unavailable or invalid reference')
        return self.feedback(cid,r)

def autonomous(s):
    s.event('b02',variant=s.variant,limit=s.trial_tokens)
    trial(s,TASK['K1'],time.monotonic()+900)
    if not s.diagnostic:evaluate(s,'K1',time.monotonic()+120)

def probe(s):
    x=s.current()
    r=s.actor('prev','preview_move',dict(frame='world',xyz_m=x['eef'],yaw_world_rad=0))
    assert r['status']=='read',r
    print(s.actor('obs','observe',{})['status'])
    print(s.actor('read','inspect_plan',dict(ref=r['ref']))['fresh'])
    print(x['steps'],s.current()['steps'])

def run(f,i,variant,session=Bound):
    pins()
    b=Body(dict(fixture14=i,initial=0,r02_hand=True,r03=True))
    try:
        s=session(b,variant)
        try:f(s)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':
    if len(sys.argv)==1:run(probe,4102,'plan')
    else:run(autonomous,int(sys.argv[1]),sys.argv[2])
