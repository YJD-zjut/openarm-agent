"""Sandboxed Python statement evaluation with a single resumable JSON boundary.

Only the controller owner can resume a yielded call. Sealed sessions await
whole-program validation. In an explicit duplex session the owner may also
accept an independent, verified statement. Saves always await final validation.
"""
import json
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic, monotonic_ns
from hashlib import sha256
from .upstream.stream_parser import IncrementalJsonCodeExtractor, StatementChunk


def _line(msg):
    return json.dumps(msg,allow_nan=False)+'\n'


class Cell:
    def __init__(self, cid, saved, deadline, note, *, output_alias=False, limits=None, echo_value=False, variables=None, data_inspection=False):
        cpu,mib,seconds,chars=limits or (2,96,5,65536)
        if any(type(k)!=int or k<=0 for k in (cpu,mib,seconds,chars)):
            raise ValueError('sandbox resources')
        self.cmd=[sys.executable,'-I','-S',str(Path(__file__).resolve().parents[1]/'r03c_child.py'),
                  str(cpu),str(mib),str(chars)]
        self.kw=dict(cwd='/',env={},text=True)
        self.cid,self.deadline,self.seconds,self.note=cid,deadline,seconds,note
        self.decoder=IncrementalJsonCodeExtractor(0)
        self.arguments=''
        self.p=None
        self.init=dict(stream=True,saved=saved,output_alias=output_alias,echo_value=echo_value)
        self.changes=None
        if variables is not None:self.init['cell_variables']=variables
        if data_inspection:
            # Stateless OpenArm cells use the same data functions. Only
            # persistent Panda cells can emit a last-binding display.
            if not echo_value:raise ValueError('inspection requires value echo')
            self.init['data_inspection']=True
        self.pending=None
        self.chunks=[]
        self.started=0
        self.taken=False
        self.closed=False

    def event(self,phase,**fields):
        self.note('stream_cell',cid=self.cid,phase=phase,host_ns=monotonic_ns(),**fields)

    def cancel(self):
        if not self.closed:
            self.closed=True
            if self.p:
                if self.p.poll() is None:self.p.kill()
                self.p.wait()
                self.p.stdout.close()
                self.p.stdin.close()
            self.event('closed' if self.taken else 'discarded',started=self.started)

    def _wait(self):
        return max(0,min(self.seconds,self.deadline-monotonic()))

    def _exchange(self,msg):
        try:
            self.p.stdin.write(_line(msg))
            self.p.stdin.flush()
        except BrokenPipeError:
            return dict(error='worker exited')
        if not select.select([self.p.stdout],[],[],self._wait())[0]:
            return dict(error='program timeout')
        line=self.p.stdout.readline()
        return json.loads(line) if line else dict(error='worker exited')

    def _advance(self):
        while self.pending is None and self.started<len(self.chunks):
            if self.p is None:
                self.p=subprocess.Popen(self.cmd,**self.kw,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
                self.p.stdin.write(_line(self.init))
            code=self.chunks[self.started]
            self.started+=1
            answer=self._exchange(dict(code=code))
            self.event('statement',idx=self.started-1,prefix=not self.taken,
                       digest=sha256(code.encode()).hexdigest(),
                       outcome=('yield' if 'call' in answer else 'done' if answer.get('ready') else 'error'))
            if not answer.get('ready'):
                self.pending=answer

    def feed(self,fragment):
        if self.taken or self.closed:raise RuntimeError('cell closed')
        self.arguments+=fragment
        for event in self.decoder.feed(fragment):
            if isinstance(event,StatementChunk):
                self.chunks.append(event.code)
                self._advance()

    def resume(self,dispatch,*,unwrap=False):
        """Resolve one yielded RPC exactly once. Stop/error remains terminal."""
        if self.closed or not self.pending or 'call' not in self.pending:
            raise RuntimeError('no pending call')
        query,self.pending=self.pending,dict(error='RPC incomplete')
        if monotonic()>=self.deadline:
            self.pending=dict(error='session deadline')
            return
        answer=dispatch(query['call'],query['args'])
        if answer['status']=='observation':
            self.pending=dict(stop=answer)
        elif answer['status'] not in ('read','motion_completed'):
            self.pending=dict(error='subcall halted',stop=answer)
        else:
            self.pending=self._exchange(answer['value'] if unwrap else answer)
            if self.pending.get('ready'):
                self.pending=None
            self._advance()

    def finish(self,cid,args,dispatch,*,unwrap=False):
        if self.closed or self.taken or cid!=self.cid:
            raise ValueError('cell identity or reuse')
        try:
            if not (self.decoder.obj_closed and self.decoder.code_closed and
                    args==json.loads(self.arguments) and self.decoder.splitter.full_code==args['code']):
                raise ValueError('incomplete or changed code')
            # Full whitelist/compile on isolated process, independent of prefix worker.
            check=dict(validate_cell=args['code'],chunks=self.chunks)
            if self.init.get('data_inspection'):check['data_inspection']=True
            try:
                reply=subprocess.run(self.cmd,**self.kw,input=_line(check),capture_output=True,
                                     timeout=self._wait())
            except subprocess.TimeoutExpired:
                return dict(error='validation timeout')
            verdict=json.loads(reply.stdout) if reply.returncode==0 and reply.stdout else dict(error='validation exited')
            if verdict.get('equivalent') is not True:
                return dict(error=verdict.get('error','statement mismatch'))
            self.taken=True
            self.event('admitted',chunks=len(self.chunks),already_started=self.started)
            if self.p is None:
                self.p=subprocess.Popen(self.cmd,**self.kw,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
                self.p.stdin.write(_line(self.init))
            while True:
                self._advance()
                if self.pending is None:
                    result=self._exchange(dict(seal=True))
                    if 'result' in result and 'cell_variables' in self.init:
                        self.changes=self._exchange(dict(session_changes=True))
                    return result
                if 'call' not in self.pending:return self.pending
                self.resume(dispatch,unwrap=unwrap)
        finally:
            self.cancel()
