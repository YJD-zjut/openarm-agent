"""EXP02-G1. Bounded physical segments, no cumulative deadline. Single writer."""
import json,time,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from r03f_loaded import airborne,deliver,propose,request,replay
from r03e_prefix import issue
from r03re_probe import Continuous,Uncapped,config,pins
from r03re_window import CLOCK
from r03f_evidence import root,events

class Live(Continuous):
    worker_flags=(CLOCK,)

def reader(run,wire,*a):
    wire['max_tokens']=4096
    wire['messages'][1]['content']=('Once the current move ends, transport the blue cube a further 30 mm '
        'in negative world X while keeping it above the table. Do not place or release. '
        'Choose your next action or abstain if uncertain.')
    return request(run,wire,*a,open_context=True)

def confirmed():
    # Reuse only proposals actually accepted and confirmed in the parent.
    for tag in ('GS11','FS46'):
        log=events(tag)
        if log[-1]['kind']!='end' or log[-1]['unknown'] or log[-1]['locked']:continue
        if tag=='GS11' and not any(e['kind']=='g_outcome' and e['result']=='motion_completed' for e in log):continue
        moves=[e['intent'] for e in log if e['kind']=='decision' and e['intent']['name']=='move']
        if not moves:continue
        c=moves[-1]
        if tag=='GS11' and json.loads((root/tag/'candidate-1.json').read_bytes())['call']!=[c['call_id'],'move',c['args']]:continue
        rows=list(map(json.loads,(root/tag/'control/audit.jsonl').read_bytes().splitlines()))
        if (c['args']['frame']=='world' and c['args']['xyz_m']==rows[-1]['cmd'].get('xyz') and
            all(not (r['errors'] or r['error']) and r['receipt']['status']=='segment_finished' for r in rows)):
            return dict(epoch=1,call=[c['call_id'],'move',c['args']],parent=tag)
    raise RuntimeError('no matched successor')

def trial(s,tag):
    with ThreadPoolExecutor(1) as pool:
        def launch():return pool.submit(propose,s.arm.run,1,reader=reader)
        future=launch() if tag=='GS11' else None
        replay(s,'ES10')
        s.event('g_boundary',tag=tag,step=airborne(s)['steps'],ns=time.monotonic_ns())
        if tag=='GS12':future=launch()
        if not future:packet=confirmed()
        while True:
            t=airborne(s)['steps']
            if future:
                if future.done():
                    packet=future.result()
                    break
            elif tag=='GS13' or t==105:break
            s.source='deterministic'
            issue(s,'wait'+str(t),'maintain_pose',reference='last_target',steps=12)
        epoch=2 if tag=='GS15' else 1
        s.event('g_delivery',step=t,epoch=epoch,ns=time.monotonic_ns(),candidate=packet)
        result=deliver(s,packet,epoch,'self' if future else 'replay')
        x=s.current()
        s.event('g_outcome',result=result,step=x['steps'],checks=x['contact_checks'],ns=time.monotonic_ns())
        print(tag,t,result,x['steps'],flush=True)

if __name__=='__main__':
    tag=sys.argv[1]
    if tag not in ('GS11','GS12','GS13','GS14','GS15'):raise ValueError(tag)
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:f.write(tag)
    b=Live(config('E02',paced=True))
    try:
        s=Uncapped(b,'conditional')
        try:trial(s,tag)
        finally:s.close()
    finally:b.close()
