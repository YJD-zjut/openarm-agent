"""Single read-only visual review requested by the caller. No simulator handle."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time

from rua_r06m.visual_input import visual_input


class Review:
    def __init__(self, client, directory):
        self.client = client
        self.directory = Path(directory)
        self.directory.mkdir(exist_ok=False)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None

    def save(self, name, value):
        with (self.directory/name).open('x') as f:
            json.dump(value, f, ensure_ascii=False, allow_nan=False)

    def submit(self, run, rows, question):
        if self.future is not None:
            raise ValueError('review already submitted')
        if not isinstance(question, str) or not question.strip():
            raise ValueError('missing question')
        selected = [dict(row) for row in rows]
        if not selected or any(r['ready_ns'] > time.monotonic_ns() for r in selected):
            raise ValueError('unready input')
        self.save('selection.json',dict(rows=selected,question=question,selected_ns=time.monotonic_ns()))
        self.future = self.executor.submit(self._infer,Path(run),selected,question)

    def _infer(self, run, rows, question):
        msg = visual_input(run,rows)
        msg['content'].insert(0,dict(type='text',text=question))
        from deploy.monitor.open_worker import PROFILE
        wire = dict(profile=PROFILE,model='qwen4',messages=[msg],tools=[],temperature=0,reasoning_effort='low')
        self.save('wire.json',wire)
        start = time.monotonic_ns()
        try:
            reply = self.client(wire)
        except Exception as error:
            result = dict(start_ns=start,returned_ns=time.monotonic_ns(),
                          status='delivery_unknown',error=type(error).__name__)
        else:
            returned = time.monotonic_ns()
            self.save('response.json',reply)
            choices = reply.get('choices') or []
            valid = (reply.get('delivery')=='reply_received' and not reply.get('error')
                     and len(choices)==1 and choices[0].get('finish_reason')=='stop'
                     and not choices[0]['message'].get('tool_calls')
                     and isinstance(choices[0]['message'].get('content'),str)
                     and bool(choices[0]['message']['content'].strip()))
            result = dict(start_ns=start,returned_ns=returned,
                          status='available' if valid else 'unusable',
                          request_id=reply.get('client_request_id'),error=reply.get('error'))
            if valid:
                result['text']=choices[0]['message']['content']
        result['ready_ns']=time.monotonic_ns()
        self.save('result.json',result)
        return result

    def poll(self):
        if self.future is None or not self.future.done():
            return None
        return dict(self.future.result())

    def close(self):
        self.executor.shutdown(wait=True)
        return self.poll()
