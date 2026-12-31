"""R03-C isolated simulation. Only the session may dispatch actions."""
import json,sys,time,subprocess,select,uuid,copy
from pathlib import Path
from r03b_batch import Batch,parse
from r03b import pins,Body,tool,trial,TASK,evaluate,CAMS
from r01_short import view
from r01_a11 import point

def program(code,saved,dispatch,deadline,*,output_alias=False,limits=None,echo_value=False):
    cpu,mib,seconds,chars=limits or (2,96,5,65536)
    if any(type(k)!=int or k<=0 for k in (cpu,mib,seconds,chars)):raise ValueError('sandbox resources')
    with subprocess.Popen([sys.executable,'-I','-S',str(Path('r03c_child.py').resolve()),str(cpu),str(mib),str(chars)],
                          cwd='/',env={},text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            msg=dict(code=code,saved=saved,output_alias=output_alias,echo_value=echo_value)
            while True:
                try:
                    p.stdin.write(json.dumps(msg,allow_nan=False)+'\n')
                    p.stdin.flush()
                except BrokenPipeError:return dict(error='child exit')
                if not select.select([p.stdout],[],[],max(0,min(seconds,deadline-time.monotonic())))[0]:
                    return dict(error='program timeout')
                line=p.stdout.readline()
                if not line:return dict(error='worker exited')
                v=json.loads(line)
                if 'call' not in v:return v
                if time.monotonic()>=deadline:return dict(error='session deadline')
                msg=dispatch(v['call'],v['args'])
                if msg['status']=='observation':return dict(stop=msg)
                if msg['status'] not in ('read','motion_completed'):
                    return dict(error='subcall halted',stop=msg)
        finally:
            if p.poll() is None:p.kill()

def protocol(choice,snapshot,*,spatial,additional_reads=()):
    try:
        calls=choice['message'].get('tool_calls') or []
        reads={'surface_point','hand_geometry','hand_relation','detail','camera_state','recall','past_view','last_receipt','read_body_state','inspect_plan','closure_history'}
        reads.update(additional_reads)
        if len(calls)>1 and all(c['function']['name'] in reads for c in calls):
            batch=[parse(dict(choice,message=dict(choice['message'],tool_calls=[c])),snapshot,spatial=spatial)[0] for c in calls]
            if len(set(v[0] for v in batch))!=len(batch):raise ValueError('duplicate')
            return batch
        return parse(choice,snapshot,spatial=spatial)
    except (ValueError,TypeError,KeyError) as e:
        calls=choice['message'].get('tool_calls',[])
        ids=[c['id'] for c in calls]
        if not ids or len(set(ids))!=len(ids) or not all(isinstance(i,str) and i for i in ids):raise
        return [(i,'invalid_batch',dict(error=str(e))) for i in ids]

class Workspace(Batch):
    parse_calls=staticmethod(protocol)
    def __init__(self,b,variant):
        super().__init__(b,variant)
        self.saved={}
        self.deadline=time.monotonic()+900
    @property
    def model_tools(self):
        options=super().model_tools
        if self.diagnostic:return options
        return options+[
            tool('workspace','Run your own restricted Python. Assign result (saved by key; read prior saved[key] as historical data). Use call("tool_name", keyword=value) returning a dict. Supports move, gripper, read_body_state, maintain_pose, surface_point, hand_geometry, hand_relation, preview_move, execute_plan, follow_plan, observe. Use if, for range, arithmetic, len/min/max/abs/sum/round, lists, synchronous list/generator comprehensions, dict indexing. No imports, attributes or print. Motion invalidates old views. Observe returns snapshot_id and ends program with images. A refusal or partial stops the program; earlier actions persist.',dict(key=dict(type='string'),code=dict(type='string')),['key','code']),
            tool('follow_plan','Execute your current preview by sampled world waypoints through OSC, same final goal/yaw. Empty hand only. Checks each segment. Direct execute_plan remains available.',dict(ref=dict(type='string'),segments=dict(type='integer',minimum=1)),['ref','segments']),
            tool('camera_state','Current dual calibration, capture pose and time. Use surface_point for depth at selected pixels.',{},[])]
    def text_call(self,text):
        return text.lstrip().startswith(('<tool_call>','<function='))
    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        ms=w['messages']
        if self.saved:
            ms[0]=dict(ms[0],content=ms[0]['content']+' Historical saved keys: '+json.dumps(list(self.saved)))
        for j,m in enumerate(ms):
            if self.camera_pair(m):
                meta=json.loads(m['content'][0]['text'])
                if not self.snapshot or meta['snapshot']['snapshot_id']!=self.snapshot['snapshot_id']:
                    ms[j]=copy.deepcopy(m)
                    ms[j]['content'][0]['text']='Historical capture, not current. '+m['content'][0]['text']
        return w
    def follow(self,a,invoke):
        ref=a.get('ref')
        n=a.get('segments')
        if set(a)!={'ref','segments'} or type(n)!=int or n<1 or type(ref)!=str or ref not in self.plans:
            raise ValueError('invalid plan/segments')
        rec=self.plans[ref]
        state=self.current()
        old=bool(self.snapshot and rec['snapshot']==self.snapshot['snapshot_id'])
        if not self.check_binding(rec,state,old):raise ValueError('stale plan')
        args=rec['args']
        _,cmd,_=self.prepare_motion('move',args,state)
        pred=rec['prediction']
        if pred['target']!=cmd or not pred['end'] or n>=pred['samples']:raise ValueError('target or path incomplete')
        from r01_shadow import Static
        import numpy as np
        fk=Static(self.arm.run/'actual.xml')
        fk.reset(fk.d.qpos.copy())
        for i in range(1,n+1):
            if not self.current()['contact_checks']['empty']:raise ValueError('load tracking not validated')
            idx=round(i*(pred['samples']-1)/n)
            xyz=cmd['xyz'] if i==n else fk.fk(np.array(self.paths[ref][idx]))[0].tolist()
            r=invoke('move',dict(args,frame='world',xyz_m=xyz) if 'snapshot_id' not in args else
                     {**{k:v for k,v in args.items() if k!='snapshot_id'},'frame':'world','xyz_m':xyz})
            if r['status']!='motion_completed':return r
        return r
    def event(self,kind,**data):
        if kind=='workspace_plan':
            if not hasattr(self,'paths'):self.paths={}
            self.paths[data['record']['ref']]=data['joints']
        return super().event(kind,**data)
    def actor(self,cid,name,a):
        if self.diagnostic:return super().actor(cid,name,a)
        if name not in {t["function"]["name"] for t in self.model_tools} and name!="invalid_batch":
            name,a="invalid_batch",dict(error="unavailable tool")
        if name not in ('workspace','follow_plan','camera_state','invalid_batch'):
            r=super().actor(cid,name,a)
            if name=='detail' and self.extra:
                self.extra['content'].insert(0,dict(type='text',text='Detail receipt '+cid+' snapshot '+str(a.get('snapshot_id'))))
            return r
        if not cid or cid in self.seen or self.log.inflight or self.unknown:raise RuntimeError('unconfirmed')
        self.seen.add(cid)
        ref=self.log.decide(self.log.obs,self.source,dict(name=name,args=a,call_id=cid,state_id=self.current()['id']))
        trail=[]
        def invoke(k,params):
            if not (k=='lower_until_support' and getattr(self,'g_program',False)) and k not in ('move','gripper','read_body_state','maintain_pose','surface_point','hand_geometry','hand_relation','preview_move','execute_plan','observe','follow_plan'):
                return dict(status='not_started',reason='unavailable',tool=k)
            if self.diagnostic or self.unknown or self.readonly or time.monotonic()+self.arm.wait_seconds>=self.deadline:
                return dict(status='not_started',reason='locked or deadline')
            key=uuid.uuid4().hex
            self.event('component',parent=ref,child=key,tool=k,args=params)
            r=self.actor(key,k,params)
            trail.append(dict(call_id=key,tool=k,status=r['status'],execution=r.get('execution'),reason=r.get('reason')))
            if k=='observe' and r['status']=='read':
                if getattr(self,'g2',False) and name=='workspace':
                    self.program_frames.append(view(self))
                else:self.extra=view(self)
                if name=='workspace' and getattr(self,'g_program',False):
                    return dict(status='read',snapshot_id=r['snapshot_id'],body=r['body'])
                return dict(status='observation',snapshot_id=r['snapshot_id'],body=r['body'])
            return r
        result={}
        try:
            if name=='invalid_batch':raise ValueError(a['error'])
            if name=='camera_state':
                if a or not self.snapshot:raise ValueError('current view required')
                result=dict(snapshot=self.snapshot,sim_s=self.current()['time'],body=self.current(),
                            cameras={c:{k:self.arm.data[c+'_'+k].tolist() for k in ('K','T')} for c in CAMS})
            elif name=='follow_plan':
                result=dict(last=self.follow(a,invoke))
            else:
                if set(a)!={'key','code'} or type(a['key'])!=str or type(a['code'])!=str:raise ValueError('key/code')
                cell=getattr(self,'pending_cell',None)
                if cell is not None:
                    result=cell.finish(cid,a,invoke)
                else:
                    result=program(a['code'],self.saved,invoke,self.deadline,output_alias=getattr(self,'output_alias',False),limits=getattr(self,'sandbox_limits',None),echo_value=getattr(self,'echo_value',False))
                if 'result' in result:self.saved[a['key']]=result['result']
        except ValueError as e:
            if self.log.inflight or self.unknown:raise
            result=dict(error=str(e))
        last=result.get('stop',result.get('last',{}))
        status=last.get('status','read')
        if status=='observation':status='read'
        if self.unknown:status='unknown'
        elif self.current()['locked'] and status=='read':status='interrupted'
        if 'error' in result and not last and not trail:status='not_started'
        return self.feedback(cid,dict(status=status,components=trail,output=result,
                                  body=None if self.unknown else self.current()))

def run(scene,fn):
    pins()
    cfg=dict(fixture14=scene,initial=0,r02_hand=True,r03=True)
    if scene==3502:cfg.update(r02_family='root6')
    b=Body(cfg)
    try:
        s=Workspace(b,'conditional')
        try:fn(s)
        finally:s.close()
    finally:b.close()

def autonomous(s):
    trial(s,TASK['K1']+(' Try writing your own Python via workspace to organize actions. You may use individual tools, revise, or finish.' if 'program' in sys.argv[2:] else ''),s.deadline)
    if not s.diagnostic:evaluate(s,'K1',time.monotonic()+120)

if __name__=='__main__':run(int(sys.argv[1]),autonomous)
