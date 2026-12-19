"""R03-G2 local Duplex. Readiness cancels only *future hold* steps.
A ready packet cannot write the physical process or replace the authorized goal.
"""
import json,time,sys,os
from pathlib import Path
from r03g_live import trial,Live,config,pins,airborne,issue
from r03g2 import Session

from r03g2_signal import mark,poll

def wait_boundary(s,future,epoch):
    x=airborne(s)
    start=x['steps']
    def ready(f):
        if not f.cancelled() and not f.exception():
            mark(s.arm.run,start,epoch,f.result()['ready_ns'])
    future.add_done_callback(ready)
    if future.done():return
    s.source='deterministic'
    r=s.actor('wait'+str(start),'maintain_pose',dict(reference='last_target',steps=12))
    if r['status']!='motion_completed' or s.unknown:
        raise RuntimeError('hold not confirmed')
    end=airborne(s)['steps']
    if end-start!=12:
        receipt=poll(s.arm.run,start,time.monotonic_ns())
        if not (0<end-start<12 and future.done() and receipt and receipt['epoch']==epoch and receipt['ready_ns']==future.result()['ready_ns']):
            raise RuntimeError('unconfirmed early handoff')
    s.event('handoff_checked',start=start,end=end,epoch=epoch,ready=future.done(),ns=time.monotonic_ns())

def fixed(s,mode):
    from r03g_duplex import delta_goal,replay
    replay(s,'ES10')
    s.source='deterministic'
    x=airborne(s)
    proposal=dict(delta_m=[-.03,0.,0.])
    start=x['steps']
    ready=time.monotonic_ns()
    if mode in ('late','cancel','unchanged'):
        issue(s,'retain','maintain_pose',reference='last_target',steps=12)
    x=airborne(s)
    epoch=2 if mode=='cancel' else 1
    s.event('fixed_candidate',origin=start,ready_ns=ready,observed=x['steps'],requested=proposal,epoch=epoch)
    if mode=='unchanged':
        issue(s,'same','maintain_pose',reference='last_target',steps=12)
    elif epoch==1:issue(s,'adjust','move',**delta_goal(x,proposal))
    else:s.event('cancelled',prior_epoch=1,current=epoch)
    s.event('fixed_end',step=airborne(s)['steps'])

if __name__=='__main__':
    modes=dict(G2S11='serial',G2S12='live',G2S13='early',G2S14='late',G2S15='cancel',G2S16='unchanged')
    tag=sys.argv[1]
    mode=modes[tag]
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:f.write(tag)
    b=Live(config('E02',paced=True))
    try:
        s=Session(b,'conditional')
        try:
            if mode in ('serial','live'):trial(s,mode=='serial',waiter=wait_boundary)
            else:fixed(s,mode)
        finally:s.close()
    finally:b.close()
