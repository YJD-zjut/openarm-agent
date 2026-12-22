"""Request-scoped generation observation. No token, time or turn cutoff."""
import json
import os
import time
from pathlib import Path

class RequestProgress:
    def __init__(self, root, identity):
        self.identity = dict(identity)
        for key in ('request_id','run_id','bridge_id','worker_pid','model_revision','service_id','gpu'):
            if key not in self.identity:
                raise ValueError('missing identity '+key)
        key=self.identity['request_id']
        if not isinstance(key,str) or not key or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in key):
            raise ValueError('invalid request_id')
        self.path=Path(root)/key
        self.path.mkdir(parents=True,exist_ok=False)
        self.tokens=[]
        self.started=time.monotonic_ns()
        self.prompt=None
        self.terminal=False
        self.record('submitted')

    def record(self,phase,**fields):
        if self.terminal:
            raise ValueError('request already terminal')
        row=dict(identity=self.identity,phase=phase,wall_ns=time.time_ns(),monotonic_ns=time.monotonic_ns(),**fields)
        with (self.path/'events.jsonl').open('a') as out:
            out.write(json.dumps(row,allow_nan=False)+'\n')
            out.flush()
        tmp=self.path/'status.tmp'
        tmp.write_text(json.dumps(row,allow_nan=False))
        os.replace(tmp,self.path/'status.json')
        return row

    def prepared(self,prompt_tokens):
        if type(prompt_tokens) is not int or prompt_tokens<=0 or self.prompt is not None:
            raise ValueError('invalid prompt length or repeated prefill')
        self.prompt=prompt_tokens
        self.record('prefill_started',prompt_tokens=prompt_tokens)

    def generated(self,ids):
        ids=list(ids)
        if self.prompt is None or len(ids)<len(self.tokens) or ids[:len(self.tokens)]!=self.tokens:
            raise ValueError('nonmonotonic generation')
        if any(type(i) is not int or i<0 for i in ids):raise ValueError('bad token')
        if len(ids)==len(self.tokens):return
        self.append(ids[len(self.tokens):])

    def append(self,delta):
        if self.prompt is None:raise ValueError('prefill not started')
        delta=list(delta)
        if not delta:return
        if any(type(i) is not int or i<0 for i in delta):raise ValueError('bad token')
        first=not self.tokens
        with (self.path/'tokens.jsonl').open('a') as out:
            out.write(json.dumps(dict(start=len(self.tokens),token_ids=delta,partial=True))+'\n')
            out.flush()
        self.tokens.extend(delta)
        self.record('first_token' if first else 'decode',generated_tokens=len(self.tokens),partial=True,
                    elapsed_ns=time.monotonic_ns()-self.started)

    def cancelled(self):
        marker=self.path/'cancel.json'
        if not marker.exists():return False
        value=json.loads(marker.read_bytes())
        if value.get('request_id')!=self.identity['request_id']:
            raise ValueError('cancel identity mismatch')
        return value.get('cancel') is True

    def finish(self,phase,**fields):
        if phase not in ('completed','failed','cancelled'):raise ValueError('invalid terminal')
        self.record(phase,generated_tokens=len(self.tokens),**fields)
        self.terminal=True

class ObserveAndCancel:
    """Transformers stopping-criteria signature; batch size one, existing model worker."""
    def __init__(self,journal):self.journal=journal
    def __call__(self,input_ids,scores,**kwargs):
        if len(input_ids)!=1:raise ValueError('single request worker required')
        offset=self.journal.prompt+len(self.journal.tokens)
        self.journal.append(input_ids[0,offset:].tolist())
        return self.journal.cancelled()
