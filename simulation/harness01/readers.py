"""Single-owner admission for read-only jobs. No actuator or physical cancellation."""
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from uuid import uuid4

@dataclass(frozen=True)
class Ticket:
    session: str
    sequence: int
    dependencies: tuple

class Reader:
    def __init__(self):
        self.session=uuid4().hex
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.seq=0
        self.jobs={}
        self.versions={}
        self.cancelled=set()

    def update(self, **revisions):
        # Increment even on A->B->A. Repeated receipt of identical data is not new evidence.
        for name,value in revisions.items():
            if not isinstance(value,str) or not value:raise ValueError(name)
            prev,n=self.versions.get(name,(None,0))
            if prev!=value:self.versions[name]=(value,n+1)

    def submit(self,names,fn,*args,**kwargs):
        if not names or 'task' not in names:raise ValueError('missing scope')
        if len(self.jobs)>=2:raise BufferError('backpressure')
        self.seq+=1
        ticket=Ticket(self.session,self.seq,tuple((k,self.versions[k]) for k in names))
        self.jobs[ticket]=self.pool.submit(fn,*args,**kwargs)
        return ticket

    def cancel(self,ticket):
        job=self.jobs[ticket]
        self.cancelled.add(ticket)
        return job.cancel()

    def receive(self,ticket,timeout=0):
        job=self.jobs[ticket]
        if ticket in self.cancelled:
            if not job.done():return 'draining',None
            self.cancelled.remove(ticket)
            del self.jobs[ticket]
            return 'cancelled',None
        if not wait([job],timeout).done:return "pending",None
        try:res=job.result()
        except Exception:
            del self.jobs[ticket]
            return 'unknown',None
        del self.jobs[ticket]
        if not all(self.versions.get(k)==v for k,v in ticket.dependencies):return 'stale',None
        return 'proposal',res

    def close(self):
        self.pool.shutdown(wait=True,cancel_futures=True)
        self.jobs.clear()
