"""Audit physical change after the active move. Task relative to boundary, not capture."""
from r03f_evidence import root,events
from r03f_phase_review import trace
from r03d_place_score import SIDE
import numpy as np
import json,gzip

def check(t):
    d=root/t
    e=events(t)
    def one(k):
        v,=[a for a in e if a['kind']==k]
        return v
    assert not e[-1]['unknown'] and not e[-1]['locked']
    assert trace(t)[:81]==trace('ES10')
    boundary,delivery,end=map(one,['g_boundary','g_delivery','g_outcome'])
    assert boundary['step']==81
    step=delivery['step']
    packet=delivery['candidate']
    assert packet['call'][1]=='move'
    goal=np.array(packet['call'][2]['xyz_m'])
    used=[a['step'] for a in e if a['kind']=='consume_candidate']
    cancel=delivery['epoch']!=packet['epoch']
    assert used==([] if cancel else [step])
    assert end['result']==('cancelled' if cancel else 'motion_completed')
    assert end['step']==len(trace(t))
    clock=list(map(json.loads,(d/'clock.jsonl').read_bytes().splitlines()))
    samples={r['step']:r for r in clock if r['kind']=='sample'}
    inputs={r['step']:r for r in clock if r['kind']=='input'}
    assert list(samples)==list(inputs)==list(range(11,end['step']+1))
    raw=[r for r in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if r['time']>=4.05-1e-9]
    xyz=lambda r:np.array(r['objects']['19']['xyz'])
    def delta(k):return ((xyz(raw[-1])-xyz(next(r for r in raw if abs(r['time']-k*.05)<1e-8)))*1000).tolist()
    air=[r for r in raw if not r['objects']['19']['links'] and {SIDE[g] for g,j,ok in r['fingers'] if ok and j==19}=={0,1}]
    result=dict(delivery_step=step,steps=end['step'],status=end['result'],goal=goal.tolist(),
        from_capture_mm=((goal-samples[packet.get('capture_step',75)]['eef'])*1000).tolist(),from_boundary_mm=((goal-samples[81]['eef'])*1000).tolist(),
        from_dispatch_mm=((goal-samples[step]['eef'])*1000).tolist(),object_since_boundary_mm=delta(81),
        object_since_dispatch_mm=delta(step),opposed_air=len(air),samples=len(raw),
        worst_lag_ms=max(r['ns']-r['due_ns'] for r in inputs.values())/1e6)
    if 'ready_ns' in packet:
        assert json.loads((d/'candidate-1.json').read_bytes())==packet
        assert packet['wire']==json.loads((d/'files.json').read_bytes())['1.wire']
        result.update(tokens=packet['spent'],send_relative_to_end_ms=(packet['send_ns']-samples[81]['ns'])/1e6,
           ready_to_input_ms=(inputs[step+1]['ns']-packet['ready_ns'])/1e6,
           capture_to_input_ms=(inputs[step+1]['ns']-packet['captured'])/1e6)
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    out={t:check(t) for t in ['GS11','GS12','GS13','GS14','GS15']}
    assert trace('GS14')[:105]==trace('GS15')
    assert len({tuple(v['goal']) for v in out.values()})==1
    assert (root/'GS11/1.wire.refs').read_bytes()==(root/'GS12/1.wire.refs').read_bytes()
    print(json.dumps(out,indent=2,allow_nan=False))
