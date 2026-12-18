"""Post-run, never used by planner. Compare matched physical horizons and first writes."""
from r03f_evidence import root,events
import json,math

def audit(tag):
    e=events(tag)
    one=lambda k:next(x for x in e if x['kind']==k)
    boundary=one('handoff_boundary')
    p=one('proposal_read')
    trace=list(map(json.loads,(root/tag/'clock.jsonl').read_bytes().splitlines()))
    def row(kind,step):return next(x for x in trace if x['kind']==kind and x['step']==step)
    slots=[x for x in e if x['kind']=='opportunity']
    actions=[x for x in slots if x['admit']]
    assert len(actions)==(boundary['mode']!='unchanged') and all(x['ready'] for x in slots)
    controls=[x for x in e if x['kind']=='dispatch' and x['wall_ns']>boundary['wall_ns']]
    assert [x['cmd']['hold_steps'] for x in controls if 'hold_steps' in x['cmd']]==[12,12]
    holds=[x for x in e if x['kind']=='receipt' and x['call_id'].startswith('wait')]
    assert len(holds)==2 and all(x['result']['physical_feedback']['actual_steps']==12 for x in holds)
    assert not e[-1]['unknown']
    s=one('end_sample')['state']
    ms=lambda t:round((t-p['captured'])/1e6,3)
    target=p['args']['xyz_m']
    def gap(i):return round(1000*math.dist(row('sample',i)['eef'],target),4)
    result=dict(boundary=boundary['step'],publish_ms=ms(row('publish',16)['ns']),read_ms=ms(p['received']),
        ready_ms=ms(p['ready_ns']),boundary_ms=ms(boundary['wall_ns']),common74_mm=gap(74),
        steps=s['steps'],terminal_mm=gap(s['steps']),terminal_speed_mm_s=1000*math.hypot(*s['grip_site_velocity_world_m_s']))
    if actions:
        i=actions[0]['step']+1
        r=next(x['result'] for x in e if x.get('call_id')=='next' and x['kind']=='receipt')
        assert r['physical_feedback']['request']['args']==p['args']
        result.update(input_step=i,input_ms=ms(row('input',i)['ns']),arrival_step=r['steps'],arrival_mm=gap(r['steps']))
    return result

if __name__=='__main__':
    tags=['FS03','FS04','FS05']
    traces=[(root/t/'evaluation/trace.jsonl').read_bytes().splitlines() for t in tags]
    assert traces[0][:50]==traces[1][:50]==traces[2][:50]
    assert traces[1][:74]==traces[2][:74]
    for t in tags:print(t,audit(t))
