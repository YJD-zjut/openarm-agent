"""F-S04. Carry out an autonomous observation and deliver it while the writer holds."""
from pathlib import Path
import json,time,sys
from concurrent.futures import ThreadPoolExecutor
from r03f_loaded import Loaded,pins,load,config,Feedback,trial,airborne
from r01_short import view
from r02_live import request

def report(run,first,m,receipt,observation,stamp,spent):
    # Only the immutable snapshot crosses the thread boundary.
    messages=first['messages']+[dict(role='assistant',content=None,tool_calls=m['tool_calls']),
        dict(role='tool',tool_call_id=receipt['call_id'],content=json.dumps(receipt['result'])),
        observation,dict(role='user',content='Report what you can establish at the new observation time and what remains uncertain. The pose controller may continue maintaining its target while you answer. No action in this report.')]
    wire={k:v for k,v in first.items() if k!='tools'}
    wire['messages']=messages
    return request(run,wire,dict(received=time.monotonic_ns(),snapshot_ns=stamp),2,spent)

def second(s):
    run=s.arm.run
    first=json.loads((run/'1.wire').read_bytes())
    m=json.loads((run/'1.response').read_bytes())['choices'][0]['message']
    plan=json.loads((run/'candidate-1.json').read_bytes())
    log=list(map(json.loads,Path(s.log.file.name).read_bytes().splitlines()))
    outcome=log[-1]
    call=plan.get('call')
    if (outcome['kind']!='loaded_outcome' or outcome['status']!='read'
        or not call or call[1:]!=['observe',{}]):
        s.event('no_report_opportunity',outcome=outcome['id'])
        return
    x=airborne(s)
    receipt,=[e for e in log if e['kind']=='receipt' and e['call_id']==call[0]]
    sample,=[e for e in log if e['kind']=='sample' and e['snapshot_id']==receipt['result']['snapshot_id']]
    if (sample['state']['id']!=x['id'] or s.snapshot['snapshot_id']!=sample['snapshot_id']
        or sample['state']['steps']!=x['steps']):raise ValueError('stale reference')
    observation=view(s)
    s.event('report_snapshot',step=x['steps'],sample=sample['id'],receipt=receipt['id'])
    with ThreadPoolExecutor(1) as pool:
        f=pool.submit(report,run,first,m,receipt,observation,sample["wall_ns"],plan["spent"])
        for i in range(11):
            y=airborne(s)
            if f.done() or i==10:
                late=not f.done()
                p=f.result()
                if p['call'] is not None:raise ValueError('report has no authority')
                s.event('report_received',snapshot_step=x['steps'],step=y['steps'],late=late,ready_ns=p['ready_ns'])
                return
            s.source='deterministic'
            r=s.actor('reportwait'+str(i),'maintain_pose',dict(reference='last_target',steps=12))
            if r['status']!='motion_completed':raise RuntimeError('wait interrupted')

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('serial','async'):raise ValueError('mode')
    pins()
    load('ES10')
    b=Loaded(config('E02'))
    try:
        s=Feedback(b,'plan')
        try:
            trial(s,mode)
            second(s)
        finally:s.close()
    finally:b.close()
