"""EXP02. ES10 confirmed prefix, Qwen4 proposes and revises a pending transfer.
Scene writer owns the colour intervention. No condition or score in model inputs.
"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from r03g2_live import Live, config, pins, Session, wait_boundary, airborne
from r03e_prefix import replay
from r03g_duplex import delta_goal
from r02_live import message, request
from r01_short import tool
from r04_event import read_live
from rua_e.moving import frame
from rua_perception.state import SelfWorld
from rua_r04.stream import Stream

CASES={f'R04S{i+11:02}':(condition,mode) for i,(condition,mode) in enumerate(
    (c,m) for c in ('cue','other','same') for m in ('live','serial','paused'))}
TASK=('After the ongoing pick, transport the held cube horizontally a further 30 mm. '
      'Use negative world X if the separate rectangular box on the table is yellow, '
      'positive world X if it is red. The cube colour is irrelevant. Do not release. '
      'Decide from the latest images. Propose one shift_world or abstain in text.')
TOOL=tool('shift_world','Propose one TCP displacement in world metres after the lift. Maintain orientation.',
          dict(delta_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)),['delta_m'])


CLEAR={f'R04S{i+31}':case for i,case in enumerate(CASES.values())}
CASES.update(CLEAR)
CUE_TASK=('After the pick, shift the held cube horizontally by 30 mm. '
          'Use the colour of the low, plain, unprinted rectangular block on the table as the signal. '
          'Ignore printed packaging and the colour of the held cube. '
          'Yellow means negative world X. Red means positive world X. '
          'Propose one shift_world tool call or abstain in text.')


def choose(run,path,turn,prior,*,clear=False):
    if turn==2:
        deadline=time.monotonic()+30
        while not path.exists():
            if time.monotonic()>=deadline:raise TimeoutError('missing capture')
            time.sleep(.002)
        evidence=read_live(path,run.name)
    else:
        evidence=dict(run=run.name,step=10,capture_ns=None,received_ns=time.monotonic_ns())
    with np.load(path,allow_pickle=False) as a:
        image=message(dict(a,velocity=a['velocity'] if turn==2 else np.zeros(3)))
    phase=('Before pick. Velocity unavailable (placeholder zero). Provisional only.' if turn==1 else
           'During the ongoing pick. Confirm or correct the unexecuted proposal '+json.dumps(prior)+'.')
    if clear and turn==2:
        if prior and prior[0]=='shift_world' and set(prior[1])=={'delta_m'}:
            from r01_api import vec
            try:prior=[prior[0],dict(delta_m=vec(prior[1]['delta_m'],3).astype(float).tolist())]
            except (TypeError,ValueError):pass
        phase=('New evidence acquired during the pick. Previous proposal is unexecuted: '
               +json.dumps(prior)+'. Issue the current tool call even if unchanged, or abstain in text.')
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,tools=[TOOL],
              messages=[dict(role='system',content='Panda simulation. Agentview then wrist. TCP metres, velocity m/s. '+phase),
                        dict(role='user',content=CUE_TASK if clear else TASK),image])
    return request(run,wire,dict(epoch=turn,source=evidence),turn,0,open_context=True)


def measure(run):
    # Separate perception audit, no colour label, seed or object id sent to the model.
    mem=SelfWorld()
    ticks=list(map(json.loads,(run/'clock.jsonl').read_bytes().splitlines()))
    stream=None
    with (run/'stream.jsonl').open('x') as out:
        for step in (15,20,44,59,71,75,81):
            path=run/('tap.npz' if step==75 else f'frame-{step}.npz')
            entry,views=frame(mem,run.name,path.read_bytes(),ticks)
            if stream is None:
                obs=views['agentview']
                yy,xx=np.where((np.ptp(obs.rgb,axis=2)>55)&obs.view.valid)
                if not len(xx):return
                j=np.argmin((yy-192)**2+(xx-192)**2)
                stream=Stream(mem,'centre-colour',obs,[int(xx[j]),int(yy[j])],run=run.name)
            for obs in views.values():
                e=stream.ingest(obs,entry['state']['capture_ns'],replay=True)
                e.update(packet_sha256=entry['state']['packet_sha256'],source_publish_ns=e.pop('published_ns'),published_ns=None)
                print(json.dumps(e,allow_nan=False),file=out)


def trial(s,mode,clear=False):
    run=s.arm.run
    a=choose(run,run/'0.npz',1,None,clear=clear)
    initial=a['call'][1:] if a['call'] else None
    s.event('queued_only',packet=a)
    with ThreadPoolExecutor(1) as pool:
        def start():return pool.submit(choose,run,run/'frame-20.npz',2,initial,clear=clear)
        future=start() if mode=='live' else None
        replay(s,'ES10')
        boundary=time.monotonic_ns()
        if future is None:future=start()
        if mode!='paused':
            while not future.done():wait_boundary(s,future,2)
        packet=future.result()
    x=airborne(s)
    call=packet['call']
    s.event('consume_review',packet=packet,prior=initial,boundary_ns=boundary,
            step=x['steps'],ns=time.monotonic_ns(),actual=x['eef'],mode=mode)
    if not call:return
    cid,name,args=call
    if name!='shift_world':raise ValueError('outside transfer interface')
    goal=delta_goal(x,args)
    s.source='self'
    s.event('resolved_shift',cid=cid,goal=goal,ns=time.monotonic_ns())
    r=s.actor(cid,'move',goal)
    s.event('shift_result',status=r['status'],step=s.current()['steps'],ns=time.monotonic_ns())


def main(tag):
    condition,mode=CASES[tag]
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:
        json.dump([condition,mode],f)
    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    try:
        s=Session(b,'conditional')
        try:trial(s,mode,tag in CLEAR)
        finally:s.close()
    finally:b.close()
    measure(b.run)


if __name__=='__main__':main(sys.argv[1])
