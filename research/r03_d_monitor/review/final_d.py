"""Read-only cross-check on an extracted b9240ff simulation directory."""
from reconcile_d import audit, load, lines, trace
import gzip
import json
from pathlib import Path
import sys

if not __debug__:
    raise RuntimeError('assertions required')
sim = Path(sys.argv[1])
base = sim/'r03c_data'
regions = load(sim/'r03d_data/region39.json')
out = {}
for tag in ['D37','D38','D39','D40-1','D40-2']:
    p = base/tag
    d = out[tag] = audit(p)
    events = lines(next(p.glob('?'*32+'.jsonl')))
    d['last_event'] = events[-1]['kind']
    if tag.startswith('D40'):
        rows = list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
        assert not any(x['error'] for x in rows)
        end = 47 if tag=='D40-1' else 58
        assert trace(p)[:end] == trace(base/'D37')[:end]
        jaw, = [x for x in rows if x['terminal'] and x['action']=='close']
        d.update(prefix=end,contacts=len(jaw['fingers']),jaw=jaw['facts'])
        if end==47:
            assert not jaw['fingers'] and jaw['facts']['empty']
        else:
            z = [x['objects']['19']['xyz'][2] for x in rows if x['terminal']]
            d['before_hold_mm'] = 1000*(z[-2]-z[0])
            assert jaw['facts']['opposed_recent'] and d['tail_bilateral_air']==126 and d['tail_min_mm']>83
        continue
    samples = {e['snapshot_id']:e['state'] for e in events if e['kind']=='sample'}
    gaps = {e['snapshot_id']:e['measurement'] for e in events if e['kind']=='depth_gap'}
    receipts = {e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    points = [k for k,v in receipts.items() if 'world_delta_m' in v and 'query' in v]
    assert points==regions[tag]
    for k in points:
        v = receipts[k]
        s = samples[v['query']['snapshot_id']]
        assert s['id']==v['state_id'] and s['time']==v['measured_sim_s']
    d['point_receipts']=len(points)
    d['turns']=[]
    paths = {}
    for i in range(1,d['requests']+1):
        w = load(p/f'{i}.wire.refs')
        msg = load(p/f'{i}.response')['choices'][0]['message']
        calls = [c['function']['name'] for c in msg.get('tool_calls') or []]
        measurements = {}
        for m in w['messages']:
            body = m['content']
            if m['role']=='tool':
                v = json.loads(body)
                if 'gap_path' in (v.get('prediction') or {}):
                    assert v==receipts[m['tool_call_id']]
                    paths.setdefault(m['tool_call_id'],i)
            if isinstance(body,list):
                for part in body:
                    text=part.get('text','')
                    if 'measured_aperture' not in text:
                        continue
                    meta=json.loads(text)
                    sid=meta['snapshot']['snapshot_id']
                    assert samples[sid]['id']==meta['snapshot']['state_id']
                    counts=meta['measured_aperture']['depth_samples_between_current_fingertips']
                    assert counts=={c:v and v['visible_samples'] for c,v in gaps[sid].items()}
                    measurements[sid]=counts
        names=[t['function']['name'] for t in w.get('tools',[])]
        d['turns'].append(dict(turn=i,gripper_offered='gripper' in names,tools=names if i==1 else len(names),calls=calls,measurements=measurements))
    d['paths_first_delivery']=paths
print(json.dumps(out,indent=2))
