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

def delta_goal(x,args):
    from r01_api import vec
    if set(args)!={'delta_m'}:raise ValueError('world displacement parameters')
    return dict(frame='world',xyz_m=(vec(x['eef'],3)+vec(args['delta_m'],3)).tolist(),
                orientation=dict(quat_xyzw=x['quat']))

def dispatch(s,packet,epoch,tag):
    call=packet['call']
    if tag!='GS17' or not call or call[1]!='shift_world':
        return deliver(s,packet,epoch,'self' if tag in ('GS11','GS12','GS16','GS17') else 'replay')
    x=airborne(s)
    if packet['epoch']!=epoch:return 'cancelled'
    goal=delta_goal(x,call[2])
    s.source='self'
    s.event('consume_candidate',step=x['steps'],epoch=epoch,cid=call[0],actual=x['eef'],resolved=goal)
    return s.actor(call[0],'move',goal)['status']

def trial(s,tag):
    with ThreadPoolExecutor(1) as pool:
        def launch(frame=None):
            def build(run,wire,info,turn,spent):
                sysmsg=wire['messages'][0]
                if frame is not None:
                    info.update(captured=frame['capture_ns'],received=time.monotonic_ns(),capture_step=81)
                    from r02_live import message
                    wire['messages'][2]=message(frame)
                    sysmsg['content']=sysmsg['content'].replace('is in progress','has ended').replace('velocity prior 50ms','instantaneous measured velocity')
                if tag=='GS17':
                    from r01_short import tool
                    sysmsg['content']=sysmsg['content'].replace('world move only','world move or shift_world')
                    wire['tools'].append(tool('shift_world','Displacement along world axes in metres from measured TCP at execution time. Keep measured orientation.',
                        dict(delta_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)),['delta_m']))
                return reader(run,wire,info,turn,spent)
            return pool.submit(propose,s.arm.run,1,reader=build)
        future=launch() if tag in ('GS11','GS17') else None
        replay(s,'ES10')
        s.event('g_boundary',tag=tag,step=airborne(s)['steps'],ns=time.monotonic_ns())
        if tag=='GS12':future=launch()
        if tag=='GS16':
            import numpy as np
            s.source='deterministic'
            before=airborne(s)
            if s.actor('fresh','observe',{})['status']!='read':raise RuntimeError('fresh capture')
            frame={k:np.array(s.arm.data[k],copy=True) for k in ('eef','quat','time','jaw','agentview','robot0_eye_in_hand')}
            frame.update(velocity=np.array(before['grip_site_velocity_world_m_s']),capture_ns=time.monotonic_ns())
            if frame['velocity'].shape!=(3,) or not np.isclose(frame['time'],4.05):raise ValueError('state')
            future=launch(frame)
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
        result=dispatch(s,packet,epoch,tag)
        x=s.current()
        s.event('g_outcome',result=result,step=x['steps'],checks=x['contact_checks'],ns=time.monotonic_ns())
        print(tag,t,result,x['steps'],flush=True)

if __name__=='__main__':
    tag=sys.argv[1]
    if tag not in ('GS11','GS12','GS13','GS14','GS15','GS16','GS17'):raise ValueError(tag)
    pins()
    with (Path('runs')/('g-attempt-'+tag)).open('x') as f:f.write(tag)
    b=Live(config('E02',paced=True))
    try:
        from r03g_motion import Extended
        s=Extended(b,'conditional')
        try:trial(s,tag)
        finally:s.close()
    finally:b.close()
