"""Clock-domain and cancellation audit of G2S11–16 from a pinned export."""
from pathlib import Path
import gzip,json
import numpy as np
from cross import raw

if not __debug__:
    raise RuntimeError('assertions required')
traces={}
for i in range(11,17):
    tag='G2S'+str(i)
    d=Path('r03c_data')/tag
    def rows(key):
        return list(map(json.loads,raw(tag,key).splitlines()))
    e=rows(next(d.glob('?'*32+'.jsonl')).name)
    group=lambda k:[x for x in e if x['kind']==k]
    clock=rows('clock.jsonl')
    trace=traces[i]=rows('evaluation/trace.jsonl')
    assert trace[:81]==list(map(json.loads,raw('ES10','evaluation/trace.jsonl').splitlines()))
    inputs={x['step']:x for x in clock if x['kind']=='input'}
    samples={x['step']:x for x in clock if x['kind']=='sample'}
    assert len(inputs)==len(samples)==len(trace)-10
    for j in range(11,len(trace)+1):
        assert inputs[j]['u']==trace[j-1]['u']
        assert inputs[j]['ns']<samples[j]['ns']
    solve=list(map(json.loads,gzip.decompress((d/'a11.jsonl.gz').read_bytes()).splitlines()))
    xyz=lambda j:np.array(next(x for x in solve if abs(x['time']-samples[j]['sim'])<1e-9)['objects']['19']['xyz'])
    print(tag,len(trace),'dx mm after 81',1000*(xyz(len(trace))-xyz(81))[0])
    for curr in group('g_current'):
        p=curr['packet']
        j=curr['step']
        assert p['epoch']==curr['turn'] and p['ready_ns']<=curr['ns']
        assert samples[j]['ns']<=curr['ns']
        assert j==len(trace) or inputs[j+1]['ns']>curr['ns']
        print('turn / source / consumed / inputs after ready / ms waiting',p['epoch'],p.get('source_step','unlogged'),j,
              sum(p['ready_ns']<a['ns']<=curr['ns'] for a in inputs.values()),
              (curr['ns']-p['ready_ns'])/1e6)
    for y in (x for x in clock if x['kind']=='yield_hold'):
        a=y['notice']
        h,=[r for r in group('handoff_checked') if r['start']==a['start']]
        c,=[x for x in group('g_current') if x['turn']==a['epoch']]
        assert a['ready_ns']==c['packet']['ready_ns']<=y['ns']<=h['ns']<=c['ns']
        assert a['epoch']==h['epoch'] and c['step']==y['step']==h['end']
        print('early handoff',a['epoch'],h['start'],h['end'])
    if i>=13:
        f,=group('fixed_candidate')
        print('fixed ready vs step 81 sample ms',(f['ready_ns']-samples[81]['ns'])/1e6,
              'observed',f['observed'],'epoch',f['epoch'])
        if i==15:
            assert len(trace)==93 and group('cancelled')
            assert not any(x['kind']=='dispatch' for x in e[e.index(f):])
assert traces[15]==traces[14][:93]==traces[16][:93]
print('equal 93-step prefix; cancel has no post-candidate dispatch')
