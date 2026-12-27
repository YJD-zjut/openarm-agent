"""Opt-in image coalescing within each Panda call. No simulator or action authority."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic_ns
from rua_r05.duplex import MotionWindow
from rua_r06.stream import MotionFeed
from rua_r06.watch import caption, render


def prepare(root, start, window, serial, observer=None):
    if serial:
        window.wait()
    # Optional provenance only. Inbox has already decoded and validated
    # every queued packet, including those superseded before rendering.
    queued = getattr(window, 'capture_records', None)

    def note(kind, **item):
        if queued is not None and kind == 'queued':
            s = item['source']
            queued.append({k:s[k] for k in ('run','step','capture_ns','received_ns','evidence')})

    feed = MotionFeed(root, start, note)
    stages = []
    image = None
    while True:
        # One last pass after the writer has returned, including a terminal publication.
        returned = window.is_set()
        feed.poll()
        item = feed.box.take()
        if item:
            src = item['source']
            if not window.started_ns <= src['capture_ns'] <= src['received_ns']:
                raise ValueError('out of window')
            image = render(root, src)
            image['content'][0]['text'] = caption(src) + image['content'][0]['text']
            stages.append(dict(step=src['step'], capture_ns=src['capture_ns'],
                               received_ns=src['received_ns'], ready_ns=monotonic_ns(),
                               evidence=src['evidence']))
            if observer is not None:
                observer.sample_once(src,image)
            feed.box.finish(item['seq'], 'prepared')
        if returned:
            return image, stages, sorted(feed.seen)
        window.wait(.01)


class Latest:
    def actor(self, cid, name, args):
        if (name not in ('move','gripper','maintain_pose','lower_until_support','execute_plan','follow_plan')
                or self.diagnostic or self.readonly or self.unknown or self.log.inflight
                or getattr(self,'pending_review',None)):
            return super().actor(cid,name,args)
        state = self.current()
        start = state['steps']
        observer = None
        if self.review_mode in ('latest-after','latest-during'):
            from rua_r07.paired import offer
            observer = offer(self,state,cid)
        task = self.active_task_event
        w = MotionWindow()
        record = getattr(self, 'record_motion_sources', False) is True
        if record:
            w.capture_records = []
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(prepare,self.arm.run,start,w,self.review_mode=='latest-serial',
                              *((observer,) if observer else ()))
            try:
                result = super().actor(cid,name,args)
            finally:
                w.finish()
            try:
                image, stages, seen = job.result()
            except Exception as exc:
                if observer is not None and observer.future is not None:
                    observer.returned(self,w,False,None)
                self.event('latest_unavailable',call_id=cid,task=task,error=type(exc).__name__)
                return result
        end = None if self.unknown or self.log.inflight else self.current()['steps']
        show = bool(image and end is not None and not self.readonly and not self.diagnostic
                    and not getattr(self,'extra',None) and self.active_task_event==task
                    and result.get('status')=='motion_completed' and result.get('execution')
                    and stages[-1]['step']==seen[-1] and start<seen[-1]<=end
                    and stages[-1]['capture_ns']<=w.returned_ns)
        self.event('latest_window',task=task,call_id=cid,mode=self.review_mode,
                   execution=result.get('execution'),start=start,end=end,seen=seen,stages=stages,
                   started_ns=w.started_ns,returned_ns=w.returned_ns,projected=show,
                   **({'capture_records':w.capture_records} if record else {}))
        if observer is not None:
            observer.returned(self,w,show,image)
        if show:
            self.extra=image
        return result
