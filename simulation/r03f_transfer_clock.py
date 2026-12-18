"""Fixed decision availability in simulation steps, not measured inference latency."""
import sys,json,time
from r03e_prefix import issue
from r03f_evidence import events,root
from r03f_loaded import airborne,deliver
from r03f_free import Meter,config,pins
from r03f_motion import Feedback

CASES={'FS51':0,'FS52':12,'FS53':24,'FS54':None}

def trial(s,tag):
    lag=CASES[tag]
    src=root/'FS46'
    log=events('FS46')
    rows=list(map(json.loads,(src/'control/audit.jsonl').read_bytes().splitlines()))
    actions=[e['intent'] for e in log if e['kind']=='decision' and e['intent']['name'] in ('gripper','move','maintain_pose')]
    if (len(actions)!=8 or log[-1]['kind']!='end' or log[-1]['locked'] or log[-1]['unknown']
        or [r['cmd'] for r in rows[1:]]!=[e['cmd'] for e in log if e['kind']=='dispatch']
        or any(r['error'] or r['errors'] or r['receipt']['status']!='segment_finished' for r in rows)):
        raise ValueError('source')
    s.source='replay'
    for k,c in enumerate(actions[:-1]):
        issue(s,str(k),c['name'],**c['args'])
    p='evaluation/trace.jsonl'
    trace=(s.arm.run/p).read_bytes()
    if airborne(s)['steps']!=98 or len(trace.splitlines())!=98 or not (src/p).read_bytes().startswith(trace):
        raise RuntimeError('handoff')
    c=actions[-1]
    if c['name']!='move' or c['args']['frame']!='world' or c['args']['xyz_m']!=rows[-1]['cmd']['xyz']:
        raise ValueError('successor')
    packet=dict(epoch=1,call=(c['call_id'],c['name'],c['args']))
    s.event('transfer_boundary',tag=tag,lag=lag,step=98,source_call=c['call_id'],clock_ns=time.monotonic_ns())
    for t in (0,12,24):
        now=airborne(s)['steps']
        if now!=98+t:raise RuntimeError('clock')
        if lag==t:
            epoch=2 if t==24 else 1
            s.event('transfer_arrival',step=now,epoch=epoch,clock_ns=time.monotonic_ns())
            status=deliver(s,packet,epoch,'replay')
            s.event('transfer_outcome',step=s.current()['steps'],status=status,clock_ns=time.monotonic_ns())
            if status!=('cancelled' if t==24 else 'motion_completed'):raise RuntimeError(status)
            airborne(s)
            return
        if t<24:
            s.source='deterministic'
            issue(s,'wait'+str(t),'maintain_pose',reference='last_target',steps=12)
    s.event('transfer_outcome',step=now,status='absent',clock_ns=time.monotonic_ns())

if __name__=='__main__':
    tag=sys.argv[1]
    if tag not in CASES or (root/tag).exists():raise ValueError('trial')
    pins()
    b=Meter(config('E02',paced=True))
    try:
        s=Feedback(b,'conditional')
        try:trial(s,tag)
        finally:s.close()
    finally:b.close()
