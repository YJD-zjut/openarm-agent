"""R08-F: irrevocable writes stay with Owner. Two untrusted, conditional
requests on independent live inputs. No environment truth in either request.
Run only in a fresh developer-controlled R07W local instance.
"""
import copy
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
from types import SimpleNamespace

from r01_a11 import validate_batch
from r01_short import view,tools
from r01_v2_count import count,usage
from r04b_window import room
from rua_r05.duplex import MotionWindow
from rua_r06.latest import prepare
from rua_r08f.runtime import Owner
from rua_r08f.stream import send
from rua_r08f.transfer import source,ReplaySession,Body,config,check,lines,pins,TRACE,digest

CASES={'F017':'airflash','F018':'steady','F019':'airother',
       'F020':'airflash','F021':'steady','F022':'airflash','F023':'steady'}
BASELINE=tuple(CASES)
LIGHT={'F073':'airflash','F074':'steady','F075':'airother'}
CASES.update(LIGHT)
AFTER_FIRST={'F020','F021'}
AFTER_LAST={'F022','F023'}
GOAL=Path('rua_r07c/history_task3.txt').read_text().strip()
SYSTEM="""Panda simulation. For this short part of the task you can propose one next tool call,
or give a plain text judgment or abstention. A proposed call is conditional on the stated ongoing
move ending as intended. No proposal authorizes action. Choose freely based on the evidence.
Images are global then wrist. TCP eef in world metres, quaternion xyzw. Distinguish an image
exposed during motion from the later state. Do not invent a measurement or execution."""
TOOLS=copy.deepcopy([tools[i] for i in (0,2,3)])
move=TOOLS[0]['function']
move['description']='Move the TCP to an absolute top-down world point in metres, retaining gripper command. Absolute yaw radians, zero aligns tool X with world X. No motion or grasp is guaranteed.'
move['parameters']['properties']['frame']['enum']=['world']
del move['parameters']['properties']['snapshot_id']


def proposal(choice):
    msg=choice['message']
    check(msg['role']=='assistant','role')
    if not msg.get('tool_calls'):
        check(choice['finish_reason']=='stop' and str(msg.get('content') or '').strip(),'response')
        return None
    call,=validate_batch(choice,{})
    cid,name,args=call
    check(name in ('move','read_body_state','observe'),'unexpected tool')
    check((name=='move' and set(args)=={'frame','xyz_m','yaw_world_rad'} and args['frame']=='world')
          or (name!='move' and not args),'binding')
    return call


def inputs(state,image,lift):
    facts={k:state[k] for k in ('eef','quat','time','steps','gap_m')}
    picture=copy.deepcopy(image)
    picture['content'][0]=dict(type='text',text='Before motion. Measured '+json.dumps(facts))
    return [dict(role='system',content=SYSTEM),dict(role='user',content=GOAL),picture,
            dict(role='user',content='A lift has been requested with this move: '+json.dumps(lift)+
            '. What would you do immediately after it, if it completes? The choice is provisional.')]


def revision(messages,draft,image):
    # A new user message, NOT a fictitious tool call/return.
    text='The earlier unexecuted proposal was '+json.dumps(draft[1:] if draft else None)+(
        '. Here is a new observation acquired during the lift. Decide the next action yourself, '
        'keeping or replacing that proposal or stopping in light of all available evidence. ')
    content=copy.deepcopy(image['content'])
    # Keep role and historical provenance. A run-local hash is not a visual feature.
    content[0]['text']=text+'Historical, not an execution receipt. '+content[0]['text'].split(
        'Not a current snapshot or permission. ')[-1]
    return [*messages,dict(role='user',content=content)]


class ReadOnly:
    """SSE transport with no access to the physical worker, session or state."""
    readonly=True
    unknown=False
    def __init__(self,folder):
        self.arm=SimpleNamespace(run=folder)
        self.events=[]
    def event(self,kind,**kw):
        self.events.append(dict(kind=kind,wall_ns=monotonic_ns(),**kw))


def effort(tag,turn):
    # Same pre-motion proposal, only the successor profile is varied.
    return 'none' if turn==2 and tag in LIGHT else 'low'


def decide(folder,turn,messages,spent,src=None,tag=None):
    trace=ReadOnly(folder)
    started=monotonic_ns()
    wire=dict(model='qwen4',reasoning_effort=effort(tag,turn),max_tokens=4096,temperature=0,stream=True,
              messages=messages,tools=TOOLS)
    audit={}
    n=count(wire,audit,allow_none=tag in LIGHT)
    wire['max_tokens']=room(n)
    # max_tokens changes output budget only. Confirm exact rendering at the real limit.
    n2=count(wire,output_limit=wire['max_tokens'],adaptive=True,engine_window=True,allow_none=tag in LIGHT)
    check(n==n2,'changed prompt length')
    raw=json.dumps(wire,allow_nan=False).encode()
    with (folder/f'{turn}.wire').open('xb') as f:f.write(raw)
    trace.event('preflight',turn=turn,wire=sha256(raw).hexdigest(),spent=spent,**audit)
    try:
        status,b=send(trace,turn,raw,float('inf'),timeout=None)
        with (folder/f'{turn}.response').open('xb') as f:f.write(b)
        check(status==200,'HTTP')
        reply=json.loads(b)
        charge=usage(n,reply,output_limit=wire['max_tokens'])
        trace.event('charge',turn=turn,status=status,spent=spent+charge)
        call=proposal(reply['choices'][0])
        return dict(turn=turn,call=call,source=src,usage=reply['usage'],ready_ns=monotonic_ns(),
                    starting_ns=started,raw=digest(folder/f'{turn}.response'))
    finally:
        with (folder/f'events-{turn}.json').open('x') as f:
            json.dump(trace.events,f,allow_nan=False)


class Reconsider:
    def __init__(self,folder,messages,prior,pool,tag=None):
        self.tag=tag
        self.folder,self.messages,self.prior,self.pool=folder,messages,prior,pool
        self.future=None
    def sample_once(self,src,image):
        if self.future is not None:return
        updated=revision(self.messages,self.prior['call'],image)
        self.future=self.pool.submit(decide,self.folder,2,updated,self.prior['usage']['total_tokens'],src,self.tag)


def confirmed(s,got,scene):
    return (not s.unknown and not s.current()['locked'] and not s.log.inflight and
            s.arm.run.name==scene and got['status']=='motion_completed' and
            s.current()['status']=='confirmed' and s.current()['contact_checks']==
            dict(empty=False,supported=False,opposed_recent=True))


def suffix(s,op,request,session_id,tag):
    run=s.arm.run
    owner=Owner(run.name,s.event)
    folder=run/'conditional'
    folder.mkdir()
    state=s.current()
    check(state['steps']==op['start'] and state['status']=='confirmed' and not state['locked'],'start')
    s.capture()
    messages=inputs(state,view(s),request['args'])
    one=decide(folder,1,messages,0)
    s.event('conditional_proposal',**one)
    check(s.current()==state and session_id==run.name,'predecessor changed')
    s.source='replay'
    cid='prefix-3'
    with ThreadPoolExecutor(2) as pool:
        w=MotionWindow()
        observer=Reconsider(folder,messages,one,pool,tag)
        serial=tag in AFTER_FIRST|AFTER_LAST
        if not serial:
            sampling=pool.submit(prepare,run,state['steps'],w,False,observer)
        try:
            got=owner.invoke(cid,request['name'],request['args'],s.actor,origin='replay',snapshot=s.snapshot['snapshot_id'])
        finally:
            w.finish()
        if serial:
            # Read only after receipt. Never seek to an event or infer a signal.
            from rua_r06.watch import render,caption
            from r04_event import read_live
            seen=sorted(int(p.stem[10:]) for p in run.glob('r05-frame-*.npz')
                        if state['steps']<int(p.stem[10:])<=s.current()['steps'])
            stages=[]
            if seen:
                step=seen[0] if tag in AFTER_FIRST else seen[-1]
                src=read_live(run/f'r05-frame-{step}.npz',run.name)
                check(w.started_ns<=src['capture_ns']<=w.returned_ns<=src['received_ns'],'post timing')
                image=render(run,src)
                image['content'][0]['text']=caption(src)+image['content'][0]['text']
                stages.append(dict(step=step,capture_ns=src['capture_ns'],received_ns=src['received_ns'],
                    ready_ns=monotonic_ns(),evidence=src['evidence']))
                observer.sample_once(src,image)
        else:
            _,stages,seen=sampling.result()
        s.event('conditional_motion',returned_ns=w.returned_ns,stages=stages,seen=seen,
                execution=got.get('execution'),start=state['steps'],end=s.current()['steps'])
        after=s.current()
        if one['call'] is not None:
            check(owner.withdraw(one['call'][0]),'withdraw old identity')
        if observer.future is None:
            s.event('conditional_no_commit',reason='no frame')
            return
        two=observer.future.result()
        s.event('conditional_review',**two)
    sample=two['source']
    valid=(confirmed(s,got,session_id) and after==s.current() and
           sample['run']==s.arm.run.name and state['steps']<sample['step']<=after['steps'] and
           w.started_ns<=sample['capture_ns']<=w.returned_ns and sample['body']=='Panda' and
           sample['evidence']=='sha256:'+digest(run/f"r05-frame-{sample['step']}.npz") and
           got['execution']==lines(run/'control/audit.jsonl')[-1]['receipt']['execution'])
    if not valid or not two['call']:
        s.event('conditional_no_commit',reason='not authorized' if not valid else 'text')
        return
    s.source='self'
    new,name,args=two['call']
    check(new not in s.seen and new not in owner.calls,'reused identity')
    result=owner.invoke(new,name,args,s.actor,origin='native',snapshot=after['id'])
    s.event('conditional_return',cid=new,status=result['status'],reason=result.get('reason'),step=s.current()['steps'])
    print(json.dumps(dict(draft=one['call'],selected=two['call'],result=result['status'],step=s.current()['steps'])),flush=True)


def run(tag):
    check(__debug__ and os.environ['EVORUA_R08F_LOADS']=='by-slot','profile')
    original,by,ops=source('F008')
    pins()
    mode=CASES[tag]
    with Path('runs/g-attempt-R08'+tag).open('x') as f:
        json.dump(dict(tag=tag,scene='R07W',signal=mode,role='matched-prefix/new native draft + revision',
                       parent=original.name,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    class Matched(Body):
        worker_flags=('--r06-'+mode,)
    body=Matched(config('R07W',paced=True))
    try:
        print(body.run,flush=True)
        check((body.run/'actual.xml').read_bytes()==(original/'actual.xml').read_bytes(),'fixture')
        s=ReplaySession(body,'conditional')
        try:
            s.source='replay'
            s.event('current_user_task',task=GOAL)
            trace=(original/TRACE).read_bytes().splitlines()
            for i,op in enumerate(ops[1:5]):
                k=op['receipt']['execution']
                intent=by[by[k]['decision']]['intent']
                check(op['receipt']['status']=='segment_finished' and not op['error'] and not op['errors'],'prefix')
                if i==3:
                    suffix(s,op,intent,body.run.name,tag)
                    return
                actual=s.actor('prefix-'+str(i),intent['name'],intent['args'])
                check(actual['status']=='motion_completed' and not s.unknown and not s.current()['locked'] and
                      lines(body.run/'control/audit.jsonl')[-1]['cmd']==op['cmd'] and
                      (body.run/TRACE).read_bytes().splitlines()==trace[:op['end']],'prefix mismatch')
        finally:s.close()
    finally:body.close()


if __name__=='__main__':run(sys.argv[1])
