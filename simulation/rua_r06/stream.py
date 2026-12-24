"""Read-only motion sensor bridge. No simulator or inference authority."""
from collections import deque
import json
from pathlib import Path
import time
from threading import Lock
from r04_event import read_live


class Inbox:
    """One producer stream per episode/body; keep explicit reads independent."""
    def __init__(self,run,body,emit):
        self.run,self.body,self.emit=run,body,emit
        self.high=0
        self.last_ns=0
        self.auto=None
        self.manual=deque()
        self.active=None
        self.lock=Lock()
        self.seq=0

    def submit(self,source,*,request=None):
        with self.lock:
            if (source['run'],source['body'])!=(self.run,self.body):
                raise ValueError('foreign source')
            n=source['step']
            stamp=source['capture_ns']
            if type(n)!=int or n<1 or type(stamp)!=int or not 0<stamp<=source['received_ns'] or not source['evidence']:
                raise ValueError('invalid evidence')
            self.seq+=1
            item=dict(seq=self.seq,source=source,request=request)
            if request is not None:
                self.manual.append(item)
            elif n<=self.high or stamp<=self.last_ns:
                self.emit('stale',**item)
                return 'stale'
            else:
                if self.auto:
                    self.emit('replaced',seq=self.auto['seq'],by=self.seq)
                self.high,self.last_ns,self.auto=n,stamp,item
            self.emit('queued',**item)
            return 'queued'

    def take(self):
        with self.lock:
            if self.active is not None:return None
            if self.manual:self.active=self.manual.popleft()
            else:self.active,self.auto=self.auto,None
            if self.active:self.emit('selected',seq=self.active['seq'])
            return self.active

    def finish(self,seq,outcome):
        with self.lock:
            if self.active is None or seq!=self.active['seq']:raise ValueError('not active')
            self.emit('returned',seq=seq,outcome=outcome)
            self.active=None


class MotionFeed:
    def __init__(self,run,start_step,emit):
        self.run=Path(run)
        self.start=start_step
        self.seen=set()
        self.box=Inbox(self.run.name,'Panda',emit)

    def poll(self):
        for n in sorted(int(p.stem[10:]) for p in self.run.glob('r05-frame-*.npz')):
            if n<=self.start or n in self.seen:continue
            packet=read_live(self.run/f'r05-frame-{n}.npz',self.run.name)
            if packet['step']!=n:raise ValueError('sensor filename mismatch')
            self.box.submit(packet)
            self.seen.add(n)


def shadow(run,out):
    # Late attach. Backlog and delivery during actual motion distinguished offline.
    with Path(out).open('x') as f:
        def emit(kind,**fields):
            print(json.dumps(dict(kind=kind,ns=time.monotonic_ns(),**fields)),file=f,flush=True)
        feed=MotionFeed(run,0,emit)
        emit('attach',run=run.name)
        while True:
            ledger,=run.glob('?'*32+'.jsonl')
            with ledger.open('rb') as log:
                last=log.readlines()[-1]
            done=last.endswith(b'\n') and json.loads(last)['kind']=='end'
            feed.poll()
            if done:
                emit('detach',frames=len(feed.seen))
                return
            time.sleep(.025)

if __name__=='__main__':
    import sys
    shadow(*map(Path,sys.argv[1:]))
