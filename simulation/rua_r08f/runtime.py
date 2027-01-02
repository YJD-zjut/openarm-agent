"""One dispatcher per isolated episode. Not a replacement for controller permissions."""
from threading import get_ident
from time import monotonic_ns
from hashlib import sha256
import json


class Owner:
    def __init__(self, run, emit):
        self.run = run
        self.emit = emit
        self.thread = get_ident()
        self.calls = {}
        self.isolated = False
        self.busy = False

    def mark(self, cid, stage, **fields):
        self.calls[cid] = stage
        self.emit('runtime_call', run=self.run, cid=cid, stage=stage,
                  host_ns=monotonic_ns(), **fields)

    def withdraw(self, cid):
        if get_ident()!=self.thread or cid in self.calls:
            return False
        self.mark(cid, 'withdrawn')
        return True

    def invoke(self, cid, tool, args, dispatch, *, origin, snapshot, read_only=False):
        if (not cid or get_ident()!=self.thread or cid in self.calls or self.busy
                or (self.isolated and not read_only)):
            raise RuntimeError('unavailable call ownership')
        fingerprint=sha256(json.dumps(args,sort_keys=True,allow_nan=False).encode()).hexdigest()
        self.mark(cid,'committed',origin=origin,tool=tool,snapshot=snapshot,args_sha=fingerprint)
        self.busy=True
        try:
            result=dispatch(cid,tool,args)
            status=result['status']
            if status=='unknown':
                self.isolated=True
            self.mark(cid,'returned',receipt=status,execution=result.get('execution'))
            return result
        except BaseException:
            self.isolated=True
            self.mark(cid,'unknown')
            raise
        finally:
            self.busy=False


def invoke(s,cid,tool,args):
    if not hasattr(s,'foundation'):
        s.foundation=Owner(s.arm.run.name,s.event)
    # An opt-in notebook is a container. Its components use this same Owner
    # individually, both before and after the final response is accounted.
    if tool=='workspace' and getattr(s,'notebook_offered',False):
        return s.accept_cell(cid,args)
    origin='program' if tool=='workspace' else 'native'
    return s.foundation.invoke(cid,tool,args,s.actor,origin=origin,
        snapshot=(s.snapshot or {}).get('snapshot_id'),read_only=s.readonly)
