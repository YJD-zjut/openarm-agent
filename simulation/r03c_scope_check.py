"""Read-only consistency of segment counters, delivered evidence and writer."""
from pathlib import Path
import json
from r02e_audit import verify

def audit(p):
    verify(p)
    def rows(f):return list(map(json.loads,f.read_bytes().splitlines()))
    log=rows(next(p.glob('?'*32+'.jsonl')))
    costs={r['receipt']['execution']:(r['start'],r['end']) for r in rows(p/'control/audit.jsonl')}
    scopes={}
    for e in log:
        if e['kind']!='receipt':continue
        r=e['result']
        if 'step_scope' not in r:continue
        a,b=costs[r['execution']]
        s=r['step_scope']
        assert b==s['session_total']==r['steps']
        if s['this_dispatch'] is not None:assert b-a==s['this_dispatch']
        scopes[e['call_id']]=s
    delivered=set()
    for e in log:
        if e['kind']!='delivery' or not e['accepted_response']:continue
        for cid in e['receipt_ids']:
            if cid in scopes:delivered.add(cid)
    print('scoped',scopes,'undelivered',sorted(set(scopes)-delivered))
    starts=[i for i,e in enumerate(log) if e.get('report_only') and e['kind']=='preflight']
    assert len(starts)<=1
    if starts:
        assert not any(e['kind']=='dispatch' for e in log[starts[0]:])
        assert 'tools' not in json.loads((p/'21.wire.refs').read_bytes())
    print('report preflight',len(starts),'answers',[e['turn'] for e in log if e['kind']=='answer'])
if __name__=='__main__':audit(Path('r03c_data/C25'))
