"""Atomic stop-at-next-boundary signal. No motion parameters or dispatch access."""
import os,json,time

def mark(run,step,epoch,ready):
    target=run/f'yield-{step}.json'
    tmp=target.with_suffix('.tmp')
    with tmp.open('x') as f:json.dump(dict(start=step,epoch=epoch,ready_ns=ready),f)
    os.replace(tmp,target)

def poll(run,step,now):
    f=run/f'yield-{step}.json'
    if not f.exists():return
    a=json.loads(f.read_bytes())
    if a['start']!=step or type(a['epoch'])!=int or not 0<a['ready_ns']<=now:
        raise ValueError('unbound hold readiness')
    return a
