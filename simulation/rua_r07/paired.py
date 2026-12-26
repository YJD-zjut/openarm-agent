"""Single optional historical review, independent of the actuator and evaluator."""
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from time import monotonic_ns
from r02_live import request


def payload(goal, image):
    return dict(model='qwen4',temperature=0,reasoning_effort='none',max_tokens=4096,tools=[],
                messages=[dict(role='system',content=(
                    'Review one historical dual image from a motion. Briefly identify task-relevant '
                    'objects and their visible evidence. Suggest a conditional next intention, or '
                    'state uncertainty. The outcome is unknown. You cannot issue commands.')),
                    dict(role='user',content=goal), dict(image,content=list(image['content']))])


def consult(folder, meta, wire):
    try:
        folder.mkdir()
        info=request(folder,wire,dict(meta),1,0,open_context=True,engine_room=True,allow_none=True)
        if info['call'] is not None:
            raise ValueError('unexpected tool')
        msg=json.loads((folder/'1.response').read_bytes())['choices'][0]['message']
        result=dict(status='advice',text=msg['content'],ready_ns=info['ready_ns'])
    except Exception as exc:
        result=dict(status='error',reason=type(exc).__name__,ready_ns=monotonic_ns())
    return dict(task=meta['task'],call_id=meta['call_id'],step=meta['source']['step'],
                evidence=meta['source']['evidence'],capture_ns=meta['source']['capture_ns'],
                scope='Historical opinion only; not state or permission.',**result)


def eligible(mode,state,used):
    return (mode in ('latest-after','latest-during') and not used and
            state.get('status')=='confirmed' and not state.get('locked',True) and
            state.get('contact_checks')==dict(empty=False,supported=False,opposed_recent=True))


class Offer:
    def __init__(self, mode, root, task, goal, cid, pool):
        self.mode,self.root,self.task,self.goal,self.cid,self.pool=mode,root,task,goal,cid,pool
        self.ref='motion-'+sha256(cid.encode()).hexdigest()
        self.sample=self.future=self.error=self.submitted=None

    def sample_once(self,src,image):
        if self.sample is not None:
            return
        self.sample=(dict(source=src,task=self.task,call_id=self.cid),payload(self.goal,image))
        if self.mode=='latest-during':
            self.submit()

    def submit(self):
        if self.future is not None or self.error or self.sample is None:
            return
        try:
            self.submitted=monotonic_ns()
            self.future=self.pool.submit(consult,self.root/'r07-opinion',*self.sample)
        except Exception as exc:
            self.error=type(exc).__name__

    def returned(self, session, window, shown, image):
        if self.sample is None:
            return
        if not window.is_set():
            raise ValueError('missing boundary')
        self.submit()
        session.auto_used=True
        if self.future is not None:
            session.review_jobs[self.ref]=self.future
        offered=shown and self.future is not None
        session.event('auto_opinion',call_id=self.cid,task=self.task,reference=self.ref,
                      source=self.sample[0]['source'],submitted_ns=self.submitted,
                      returned_ns=window.returned_ns,offered=offered,error=self.error)
        if offered:
            # Keep every original image part. The reference never carries advice.
            image['content'].append(dict(type='text',text='Optional read_review reference for a '
                'historical image review of this command, possibly pending. Not permission. '+self.ref))


def offer(session,state,cid):
    if not eligible(session.review_mode,state,getattr(session,'auto_used',False)):
        return None
    if not hasattr(session,'review_pool'):
        session.review_pool=ThreadPoolExecutor(max_workers=1)
        session.review_jobs={}
    return Offer(session.review_mode,session.arm.run,session.active_task_event,
                 session.active_task,cid,session.review_pool)
