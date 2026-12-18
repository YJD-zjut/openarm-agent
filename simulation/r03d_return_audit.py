"""Post-run diagnostics only. Do not expose positions or scores to an agent."""
from pathlib import Path
import json,math,gzip,sys
from r01_a11_score import evidence
from r01_d046 import score_history,digest

def audit(tag):
    folder=Path('r03c_data')/tag
    with gzip.open(folder/'a11.jsonl.gz') as f:rows=list(map(json.loads,f))
    trace=(folder/'evaluation/trace.jsonl').read_bytes().splitlines()
    cmds=list(map(json.loads,(folder/'control/audit.jsonl').read_bytes().splitlines()))
    assert len(trace)==cmds[-1]['end'] and len(rows)==25*len(trace)+len(cmds)
    ref=Path('r03c_data/D14-1/evaluation/trace.jsonl') if tag=='D18' else Path('r03c_data/D15/evaluation/trace.jsonl')
    n=86 if tag=='D18' else 100
    assert trace[:n]==ref.read_bytes().splitlines()[:n]
    start=next(x for x in rows if x['terminal'])
    obj=lambda x:x['objects']['19']
    first=next((x for x in rows if x['error']),None)
    result=dict(prefix=n,steps=len(trace),error=first and first['error'],index=first and first['index'],
                final_status=cmds[-1]['receipt']['status'])
    if first or any(a['receipt']['status']!='segment_finished' or a['error'] for a in cmds):return result
    raw=Path('runs')/json.loads(folder.with_suffix('.json').read_bytes())['id']
    assert evidence(raw/'evaluation',len(trace),[digest(a) for a in cmds])==rows
    release=next(i for i,r in enumerate(rows) if r['terminal'] and r['action']=='release')
    tail=rows[release:]
    xyz=lambda x:obj(x)['xyz']
    result.update(displacement_m=[a-b for a,b in zip(xyz(tail[-1]),xyz(start))],
                  tail_steps=len(trace)-next(a['end'] for a in cmds if a['action']=='release'),
                  table_all=all(set(obj(x)['links'])=={1} for x in tail),
                  released_all=all(not x['fingers'] for x in tail),
                  tail_max_mm=max(math.dist(xyz(tail[0]),xyz(x))*1000 for x in tail),
                  peak_dz_m=max(xyz(x)[2]-xyz(start)[2] for x in rows),
                  max_other_mm=max(math.dist(start['objects']['21']['xyz'],x['objects']['21']['xyz'])*1000 for x in rows if x['time']>=start['time']))
    if tag=='D18':
        last=[r for r in tail if r['time']>=rows[-1]['time']-.6]
        result['last_12_max_dx_m']=max(xyz(x)[0]-xyz(start)[0] for x in last)
        assert result['tail_steps']>=12 and result['last_12_max_dx_m']<=-.05
        assert result['table_all'] and result['released_all'] and result['peak_dz_m']>.03
    return result
if __name__=='__main__':print(json.dumps({k:audit(k) for k in sys.argv[1:]},indent=2))
