"""One independent image-based successor suggestion, without a body handle."""
import io
import json
from pathlib import Path
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import numpy as np
from r02_live import message,request
from rua_r05.duplex import MotionWindow
from rua_r06.stream import MotionFeed


def render(run,entry):
    raw=(run/f"r05-frame-{entry['step']}.npz").read_bytes()
    if 'sha256:'+sha256(raw).hexdigest()!=entry['evidence']:
        raise ValueError('packet changed')
    with np.load(io.BytesIO(raw),allow_pickle=False) as frame:
        return message(frame)


def review_step(initial,mode):
    # The post-step image at initial+1 precedes the renderer intervention.
    if mode in ('early-live','early-serial','early-pull','frame-live','frame-serial'):
        return ((initial+1)//5+1)*5
    if mode in ('live','serial'):
        return (initial//5+2)*5
    raise ValueError('unknown review mode')


def advise(root,folder,initial,goal,call_id,mode,window):
    """Pick the same target sample in both arms. Never infer a movement outcome."""
    if mode=='frame-serial':
        window.wait()
    step=review_step(initial,mode)
    def emit(kind,**fields):
        with (folder/'feed.jsonl').open('a') as log:
            print(json.dumps(dict(kind=kind,ns=time.monotonic_ns(),**fields)),file=log)
    feed=MotionFeed(root,initial,emit)
    while True:
        returned=window.is_set()
        feed.poll()
        if step in feed.seen:break
        if returned:
            return dict(status='no_target_frame',step=step)
        window.wait(.01)
    from r04_event import read_live
    packet=read_live(root/f'r05-frame-{step}.npz',root.name)
    if packet['step']!=step or packet['capture_ns']<window.started_ns:
        raise ValueError('frame identity')
    if mode in ('serial','early-serial'):window.wait()
    image=render(root,packet)
    if mode in ('frame-live','frame-serial'):
        image['content'][0]['text']=caption(packet)+image['content'][0]['text']
        return dict(status='frame',step=step,evidence=packet['evidence'],
                    capture_ns=packet['capture_ns'],received_ns=packet['received_ns'],
                    ready_ns=time.monotonic_ns(),frame=image)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='none',max_tokens=4096,
              tools=[],messages=[dict(role='system',content=
                'Review one pair of historical images taken during a gripper operation. '
                'Give a brief observation and suggest what to do next for this goal, or state uncertainty. '
                'The eventual motion outcome is unknown. You cannot issue commands.'),
                dict(role='user',content=goal),image])
    info=request(folder,wire,dict(source=packet,call_id=call_id),1,0,
                 open_context=True,engine_room=True,allow_none=True)
    if info['call'] is not None:raise ValueError('unexpected advice tool')
    r=json.loads((folder/'1.response').read_bytes())
    return dict(status='advice',step=step,evidence=packet['evidence'],
                text=r['choices'][0]['message']['content'],send_ns=info['send_ns'],
                ready_ns=info['ready_ns'],capture_ns=packet['capture_ns'],spent=info['spent'])


def background(root,folder,start,goal,cid,window,gid):
    # No session or writer handle. Retain even a result never read by the policy.
    try:
        outcome=advise(root,folder,start,goal,cid,'early-pull',window)
    except Exception as exc:
        outcome=dict(status='error',reason=type(exc).__name__)
    result=dict(task=gid,call_id=cid,scope='Historical opinion only, not current evidence or permission.',
                **outcome)
    with (folder/'background.json').open('x') as f:
        json.dump(result,f,allow_nan=False)
    return result


def caption(packet):
    return f"Historical dual image during this command, step {packet['step']}, {packet['evidence']}. Not a current snapshot or permission. "


class Watch:
    def actor(self,cid,name,args):
        if (name!='gripper' or not isinstance(args,dict) or args.get('command')!='close'
                or self.diagnostic or self.unknown or self.readonly or self.log.inflight
                or getattr(self,'pending_review',None) or getattr(self,'watch_started',False)):
            return super().actor(cid,name,args)
        self.watch_started=True
        root=self.arm.run
        folder=root/'r06-opinion'
        folder.mkdir()
        goal=self.active_task
        gid=self.active_task_event
        start=self.current()['steps']
        w=MotionWindow()
        self.event('watch_start',task=gid,call_id=cid,mode=self.review_mode,
                   started_ns=w.started_ns,start_step=start)
        if self.review_mode=='early-pull':
            if not hasattr(self,'review_pool'):
                self.review_pool=ThreadPoolExecutor(max_workers=1)
                self.review_jobs={}
            ref='motion-'+sha256(cid.encode()).hexdigest()
            self.review_jobs[ref]=self.review_pool.submit(background,root,folder,start,goal,cid,w,gid)
            try:
                result=super().actor(cid,name,args)
            finally:
                w.finish()
                self.event('watch_return',call_id=cid,returned_ns=w.returned_ns)
            offered=(not self.unknown and not self.readonly and not self.diagnostic
                     and not self.log.inflight and self.active_task_event==gid
                     and result.get('status')=='motion_completed' and bool(result.get('execution'))
                     and not getattr(self,'extra',None))
            self.event('watch_reference',task=gid,call_id=cid,reference=ref,offered=offered)
            if offered:
                self.extra=dict(role='user',content='Optional read_review reference for a background image review '
                    'of this command. May be pending. Historical only, not permission or a current measurement. '
                    +json.dumps(dict(reference=ref,task=gid,source_call=cid)))
            return result
        with ThreadPoolExecutor(max_workers=1) as pool:
            job=pool.submit(advise,root,folder,start,goal,cid,self.review_mode,w)
            try:
                result=super().actor(cid,name,args)
            finally:
                w.finish()
                self.event('watch_return',call_id=cid,returned_ns=w.returned_ns)
            try:
                advice=job.result()
            except Exception as exc:
                self.event('watch_failed',call_id=cid,error=repr(exc))
                raise
        frame=advice.pop('frame',None)
        usable=(advice['status'] in ('advice','frame') and not self.unknown and not self.readonly
                and result.get('status')=='motion_completed'
                and not self.log.inflight and not self.diagnostic and self.active_task_event==gid
                and advice['capture_ns']<=w.returned_ns and result.get('execution')
                and not getattr(self,'extra',None))
        self.event('watch_result',call_id=cid,task=gid,projected=bool(usable),**advice)
        if usable and advice['status']=='frame':
            self.extra=frame
        elif usable:
            body=dict(task=gid,source_call=cid,sample=advice['step'],evidence=advice['evidence'],
                      historical_opinion=advice['text'])
            self.extra=dict(role='user',content='Automatic read-only model opinion during this command. '
                'Not a user instruction, current measurement, authorization or proof. '
                'Decide independently. '+json.dumps(body,ensure_ascii=False))
        return result
