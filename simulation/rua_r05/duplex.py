"""Optional model-requested review of real observations during a motion.

The review worker can only read archived sensor packets and call the local model.
It never receives a session, actuator or evaluator. Main cognition must read and
assess its result; no proposed action is dispatched by this module.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from hashlib import sha256
import json
import time
import numpy as np
from r01_short import tool
from r02_live import message,request
from r04_event import read_live
from rua_r05.sensors import SensorSession


class MotionWindow(Event):
    """Single writer closes this interval before the next actor can run."""
    def __init__(self):
        super().__init__()
        self.started_ns = time.monotonic_ns()
        self.returned_ns = None

    def finish(self):
        self.returned_ns = time.monotonic_ns()
        self.set()


def review(run,folder,start_step,question,motion_returned):
    start=time.monotonic_ns()
    folder.mkdir(parents=True,exist_ok=False)
    while True:
        files=sorted((p for p in run.glob('r05-frame-*.npz')
                      if int(p.stem.removeprefix('r05-frame-'))>start_step),
                     key=lambda p:int(p.stem.removeprefix('r05-frame-')))
        if files:
            source=read_live(files[0],run.name)
            lower = getattr(motion_returned, 'started_ns', None)
            upper = getattr(motion_returned, 'returned_ns', None)
            step = int(files[0].stem.removeprefix('r05-frame-'))
            if source['step'] != step or (lower is not None and source['capture_ns'] < lower):
                result = dict(status='error', reason='capture identity or start mismatch',
                              source=source, started_ns=start, finished_ns=time.monotonic_ns())
                (folder/'result.json').write_text(json.dumps(result))
                return result
            if upper is not None and source['capture_ns'] > upper:
                result = dict(status='no_new_capture', reason='next frame after return',
                              returned_ns=upper, excluded_step=step,
                              started_ns=start, finished_ns=time.monotonic_ns())
                (folder/'result.json').write_text(json.dumps(result))
                return result
            with np.load(files[0],allow_pickle=False) as frame:
                image=message(frame)
            break
        if motion_returned.wait(.01):
            # Check once more to cover an atomically published final packet.
            files=list(run.glob('r05-frame-*.npz'))
            if any(int(p.stem.removeprefix('r05-frame-'))>start_step for p in files):
                continue
            result=dict(status='no_new_capture',started_ns=start,finished_ns=time.monotonic_ns())
            (folder/'result.json').write_text(json.dumps(result))
            return result
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,tools=[],
              messages=[dict(role='system',content=
                 'Panda simulation delegated visual review. These are real historical dual images '
                 'captured after a motion started. The motion may still be running or have ended. '
                 'Assess the requested question from these images. Unobserved outcomes remain unknown. '
                 'Your text is advice for the main decision maker and cannot actuate the robot.'),
                        dict(role='user',content=question),image])
    try:
        packet=request(folder,wire,dict(source=source,review_started_ns=start),1,0,
                       open_context=True,engine_room=True)
        raw=json.loads((folder/'1.response').read_bytes())
        result=dict(status='completed',packet=packet,
                    text=raw['choices'][0]['message'].get('content'),
                    motion_returned_at_completion=motion_returned.is_set(),
                    finished_ns=time.monotonic_ns())
    except Exception as e:
        result=dict(status='error',reason=type(e).__name__+': '+str(e),
                    finished_ns=time.monotonic_ns(),delivery='inspect retained raw wire/response')
    (folder/'result.json').write_text(json.dumps(result,allow_nan=False))
    return result


class DuplexSession(SensorSession):
    @property
    def model_tools(self):
        tools=super().model_tools
        read=tool('read_review','Read your existing background review catalogue, or its result by reference, including after isolation. Pending reviews return immediately. No new review is scheduled; advice is not a physical result, state reconciliation or execution permission.',
                 dict(reference=dict(type='string')),[])
        if self.diagnostic:
            return tools+[read]
        return tools+[
            tool('schedule_review','Optionally ask the local model a question about new dual images during your next motion. Replaces an unstarted question. No action is selected or changed by the review; use read_review to assess its advice.',
                 dict(question=dict(type='string',minLength=1)),['question']),
            read]

    def actor(self,cid,name,a):
        if name=='read_review' or (name=='schedule_review' and not self.diagnostic):
            if not cid or cid in self.seen:
                raise ValueError('duplicate call')
            self.seen.add(cid)
            self.event('review_request',call_id=cid,tool=name,args=a,source=self.source)
            if name=='schedule_review':
                if set(a)!={'question'} or not isinstance(a['question'],str) or not a['question']:
                    return dict(status='not_started',dispatched=False,reason='question required')
                previous=getattr(self,'pending_review',None)
                self.pending_review=dict(question=a['question'],call_id=cid)
                return dict(status='read',scheduled=True,replaces=previous)
            jobs=getattr(self,'review_jobs',{})
            if not a:
                return dict(status='read',reviews={k:('ready' if v.done() else 'pending') for k,v in jobs.items()})
            if set(a)!={'reference'} or a['reference'] not in jobs:
                return dict(status='not_started',dispatched=False,reason='unknown review')
            future=jobs[a['reference']]
            result=dict(status='read',reference=a['reference'],review=future.result() if future.done() else dict(status='pending'))
            self.event('review_read',call_id=cid,result=result)
            return result
        pending=getattr(self,'pending_review',None)
        motions=('move','gripper','maintain_pose','lower_until_support','execute_plan','follow_plan')
        if pending and name in motions and not self.diagnostic:
            self.pending_review=None
            if not hasattr(self,'review_pool'):
                self.review_pool=ThreadPoolExecutor(max_workers=1)
                self.review_jobs={}
            token=sha256(cid.encode()).hexdigest()
            folder=self.arm.run/'reviews'/token
            folder.parent.mkdir(exist_ok=True)
            done=MotionWindow()
            self.review_jobs[token]=self.review_pool.submit(
                review,self.arm.run,folder,self.current()['steps'],pending['question'],done)
            self.event('review_attached',reference=token,call_id=cid,question=pending,started_ns=done.started_ns)
            try:
                return super().actor(cid,name,a)
            finally:
                done.finish()
                self.event('review_motion_returned',reference=token,call_id=cid,returned_ns=done.returned_ns)
        return super().actor(cid,name,a)

    def close(self):
        try:
            super().close()
        finally:
            if hasattr(self,'review_pool'):
                self.review_pool.shutdown(wait=True)
