"""One outstanding request, one deadline, no reuse after uncertainty."""
import json
import os
import select
import time
import numpy as np
from r01_bound_run import Witness


class TimedWitness(Witness):
    wait_seconds = 30

    def record_io(self, **fields):
        with (self.run/'io.jsonl').open('a') as stream:
            print(json.dumps(dict(pid=self.p.pid,index=self.i,clock=time.monotonic(),**fields)),file=stream)

    def frame(self, command):
        if getattr(self,'quarantined',False):
            raise RuntimeError('quarantined')
        deadline = time.monotonic()+self.wait_seconds
        try:
            self.record_io(command=command,deadline=deadline)
            payload = (json.dumps(command)+'\n').encode()
            fd = self.p.stdin.fileno()
            os.set_blocking(fd,False)
            if os.write(fd,payload)!=len(payload):
                raise IOError('partial command')
            buf = b''
            while True:
                left = deadline-time.monotonic()
                if left<=0 or not select.select([self.p.stdout],[],[],left)[0]:
                    raise TimeoutError('READY deadline')
                chunk = os.read(self.p.stdout.fileno(),4096)
                if not chunk:
                    raise EOFError('worker exited')
                buf += chunk
                if len(buf)>65536:
                    raise ValueError('oversized worker line')
                while b'\n' in buf:
                    line,buf = buf.split(b'\n',1)
                    if line.strip().startswith(b'READY'):
                        if line.strip()!=f'READY {self.i}'.encode() or buf:
                            raise ValueError('unexpected READY')
                        if time.monotonic()>=deadline:
                            raise TimeoutError('late READY')
                        self.record_io(ready=line.decode())
                        with np.load(self.run/f'{self.i}.npz') as packet:
                            self.data=dict(packet)
                        self.d.time=float(self.data['time'])
                        self.i+=1
                        return
        except Exception as exc:
            self.quarantined=self.locked=True
            if self.p.poll() is None:
                self.p.kill()
            try:
                self.p.wait(timeout=3)
            finally:
                self.record_io(status='unknown',reason=repr(exc),exit=self.p.poll())
            raise


from r01_session import Session


class TimedSession(Session):
    def capture(self):
        try:
            return super().capture()
        except Exception:
            if not getattr(self.arm,'quarantined',False):
                raise
            self.unknown=True
            self.readonly=True
            self.log.locked=True
            self.event('observation_unknown')
            raise

    def call(self,call_id,name,args,state_id):
        try:
            return super().call(call_id,name,args,state_id)
        except Exception:
            if name!='observe' or not self.unknown:
                raise
            return self.feedback(call_id,dict(status='unknown',reason='observation_unavailable'))
