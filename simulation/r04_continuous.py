"""Controlled EXP02: two independent consumers of the same in-flight images.
No ground truth, no queue of actuator commands. A first proposal is never authorized.
"""
import json
import time
import sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from r04_duplex import (choose,Live,config,pins,Session,frame,SelfWorld,Stream,
                        replay,wait_boundary,airborne,delta_goal)
from pathlib import Path
from r04_event import read_live

CASES={'R04S61':'cue','R04S62':'other','R04S63':'same','R04S64':'same','R04S65':'same'}


def observe(run):
    memory=SelfWorld()
    stream=None
    with (run/'stream.jsonl').open('x') as out:
        for step in (15,20,44,59,71,75,81):
            deadline=time.monotonic()+30
            while True:
                clock=run/'clock.jsonl'
                raw=clock.read_bytes() if clock.exists() else b''
                ticks=[json.loads(r) for r in raw.split(b'\n')[:-1]]
                if any(t['kind']=='publish' and t['step']==step for t in ticks):
                    break
                if time.monotonic()>=deadline:
                    raise TimeoutError('no published sample')
                time.sleep(.005)
            path=run/('tap.npz' if step==75 else f'frame-{step}.npz')
            entry,views=frame(memory,run.name,path.read_bytes(),ticks)
            if stream is None:
                obs=views['agentview']
                yy,xx=np.where((np.ptp(obs.rgb,axis=2)>55)&obs.view.valid)
                if not len(xx):
                    return 'no cue'
                j=np.argmin((yy-192)**2+(xx-192)**2)
                stream=Stream(memory,'centre-colour',obs,[int(xx[j]),int(yy[j])],run=run.name)
            for obs in views.values():
                event=stream.ingest(obs,entry['state']['capture_ns'])
                event.update(packet_sha256=entry['state']['packet_sha256'],
                             source_publish_ns=entry['state']['published_ns'])
                print(json.dumps(event,allow_nan=False),file=out,flush=True)
    return len(stream.log)


def update(run,prior):
    packet=choose(run,run/'frame-20.npz',2,prior,clear=True)
    call=packet['call']
    # Comparison of two actual decisions, not ground truth about a scene change.
    revision='unresolved'
    if call and prior and call[1]==prior[0]=='shift_world':
        from r01_api import vec
        old,new=[vec(args['delta_m'],3) for args in (prior[1],call[2])]
        revision='stable' if np.array_equal(old,new) else 'changed'
    record=dict(source=packet['source'],ready_ns=packet['ready_ns'],revision=revision,
                proposed=call,previous=prior,authority='proposal_only',ns=time.monotonic_ns())
    with (run/'revision.json').open('x') as f:
        json.dump(record,f)
    return packet


def trial(s):
    run=s.arm.run
    first=choose(run,run/'0.npz',1,None,clear=True)
    prior=first['call'][1:] if first['call'] else None
    s.event('queued_only',packet=first)
    with ThreadPoolExecutor(2) as pool:
        stream=pool.submit(observe,run)
        future=pool.submit(update,run,prior)
        replay(s,'ES10')
        boundary=time.monotonic_ns()
        while not future.done():
            wait_boundary(s,future,2)
        packet=future.result()
        count=stream.result()
    body=airborne(s)
    fresh=read_live(run/'frame-20.npz',run.name)
    if (packet['epoch']!=2 or fresh['step']!=20 or
        any(packet['source'][k]!=fresh[k] for k in ('run','body','evidence','step','capture_ns'))):
        raise ValueError('packet binding')
    s.event('consume_review',packet=packet,prior=prior,boundary_ns=boundary,
            step=body['steps'],ns=time.monotonic_ns(),actual=body['eef'],mode='live',samples=count)
    if not packet['call']:
        return
    cid,name,args=packet['call']
    if name!='shift_world':
        raise ValueError('outside transfer interface')
    goal=delta_goal(body,args)
    s.source='self'
    s.event('resolved_shift',cid=cid,goal=goal,ns=time.monotonic_ns())
    r=s.actor(cid,'move',goal)
    s.event('shift_result',status=r['status'],step=s.current()['steps'],ns=time.monotonic_ns())
    if r['status']=='motion_completed' and not s.unknown:
        airborne(s)
        s.source='deterministic'
        tail=s.actor('tail','maintain_pose',dict(reference='last_target',steps=12))
        s.event('observed_tail',status=tail['status'],ns=time.monotonic_ns())


def main(tag):
    pins()
    condition=CASES[tag]
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:
        json.dump([condition,'live'],f)
    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    try:
        s=Session(b,'conditional')
        try:
            if tag=='R04S64':
                from r03g2_signal import mark
                replay(s,'ES10')
                x=airborne(s)
                s.source='deterministic'
                s.event('synthetic_notice',step=x['steps'])
                mark(s.arm.run,x['steps'],2,time.monotonic_ns())
                r=s.actor('controlled_wait','maintain_pose',dict(reference='last_target',steps=12))
                print('hold',r['status'],r.get('reason'),s.current()['steps'])
            else:trial(s)
        finally:s.close()
    finally:b.close()


if __name__=='__main__':main(sys.argv[1])
