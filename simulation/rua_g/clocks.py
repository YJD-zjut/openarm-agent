"""Independent clock regression. No relabeling historical data as G trials."""
import hashlib, json, re, math, sys
from pathlib import Path
if not __debug__:raise RuntimeError('need assertions')


def clocks(tag):
    d=Path('r03c_data')/tag
    files=json.loads((d/'files.json').read_bytes())
    def load(key):
        if key.endswith('.wire'):
            raw=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(d.parent/(m[1].decode()+'.b64')).read_bytes(),(d/(key+'.refs')).read_bytes())
        else:
            raw=(d/key).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==files[key],key
        return list(map(json.loads,raw.splitlines())) if key.endswith('jsonl') else json.loads(raw)
    ticks=load('clock.jsonl')
    trace=load('evaluation/trace.jsonl')
    events=load(next(d.glob('?'*32+'.jsonl')).name)
    audit=load('control/audit.jsonl')
    inputs=[x for x in ticks if x['kind']=='input']
    samples=[x for x in ticks if x['kind']=='sample']
    steps={}
    previous=-1
    for u,s in zip(inputs,samples,strict=True):
        i=u['step']
        assert previous<u['ns']<s['ns'] and i==s['step'] and i not in steps
        assert trace[i-1]['step']==i and trace[i-1]['u']==u['u']
        steps[i]=(u,s)
        previous=s['ns']
    assert list(steps)==list(range(audit[0]['end']+1,len(trace)+1))
    for link in (x for x in events if x['kind']=='candidate_link'):
        i=link['turn']
        for key,field in [('wire','wire'),('response','response_sha')]:
            name=str(i)+'.'+key
            load(name)
            assert link[field]==files[name]
        timeline=[link[k] for k in ['captured','received','send_ns','response_ns','ready_ns','wall_ns'] if k in link]
        assert timeline==sorted(timeline)
        a=link['handoff_steps']
        cmd=link.get('call')
        overlaps=[n for n,(u,s) in steps.items() if link['send_ns']<=u['ns']<=link['response_ns']]
        print(tag,i,'capture-to-ready ms',(timeline[-2]-timeline[0])/1e6 if 'captured' in link else None,'input overlap',len(overlaps),
              'within prefix',sum(j<=audit[4]['end'] for j in overlaps),'call',cmd[1] if cmd else None)
        if not cmd or cmd[1]!='move':continue
        stop,=[x for x in events if x['kind']=='handoff' and x['turn']==i]
        if stop['status']!='motion_completed':
            print('no validated handoff',stop['status'])
            continue
        b=stop['steps']
        row,=[x for x in audit if x['start']==a and x['end']==b]
        dispatch,=[x for x in events if x['kind']=='dispatch' and x['execution']==row['receipt']['execution']]
        assert dispatch['cmd']==row['cmd'] and link['ready_ns']<=dispatch['wall_ns']<=stop['wall_ns']
        if a==b:
            print('zero step, no input attributed')
            continue
        u,s=steps[a+1]
        assert dispatch['wall_ns']<=u['ns']<=s['ns']<=stop['wall_ns']
        print('successor',a+1,b,'first change mm',1000*math.dist(steps[a][1]['eef'],s['eef']))


for tag in sys.argv[1:]:
    clocks(tag)
