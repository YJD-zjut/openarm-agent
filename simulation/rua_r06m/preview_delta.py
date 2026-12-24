"""Same-state geometric deltas. No ranking, suggested point, stopping or execution."""
import json
from math import dist,isfinite
from pathlib import Path
import sys
from rua_r06m.choice_history import audit

def compare(previous,current):
    if not previous or any(current.get(k)!=previous.get(k) or current.get(k) is None
                           for k in ('snapshot','operation','sim_s')):
        return None
    if current.get('status')!='present' or previous.get('status')!='present':
        return None
    for item in (previous,current):
        if any(len(item[k])!=2 or not all(type(v) in (float,int) and isfinite(v) for v in item[k])
               for k in ('xy','margin_m','edge_m')):
            return None
    return dict(from_turn=previous['turn'],xy_shift_m=dist(previous['xy'],current['xy']),
                wrist_margin_delta_m=[a-b for a,b in zip(current['margin_m'],previous['margin_m'])],
                table_center_margin_delta_m=[a-b for a,b in zip(current['edge_m'],previous['edge_m'])],
                same_checks=previous['checks']==current['checks'],
                same_clear=previous['nominal_clear']==current['nominal_clear'])

def review(root):
    rows=audit(root)['rows']
    previous=None
    for r in rows:
        if r['status']!='present':
            previous=None
            continue
        req=root/(str(r['turn']+1)+'.request.json')
        msg,=[m for m in json.loads(req.read_bytes())['messages']
              if m['role']=='tool' and m.get('tool_call_id')==r['call']]
        raw=json.loads(msg['content'])
        r.update(edge_m=raw['geometry']['table_edge_margins_xy'],checks=raw['checks'])
        r['comparison']=compare(previous,r)
        previous=r
    pairs=[r for r in rows if r.get('comparison')]
    assert pairs
    sample=pairs[0]
    for k in ('snapshot','operation','sim_s','status'):
        assert compare(sample,dict(sample,**{k:None})) is None
    shifted=dict(sample,checks=[dict(result='different')])
    assert not compare(sample,shifted)['same_checks']
    assert compare(sample,dict(sample,xy=[float('nan'),0])) is None
    summary=dict(pairs=len(pairs),same_checks=sum(r['comparison']['same_checks'] for r in pairs),
        new_xy_same_checks=[r['turn'] for r in pairs if r['comparison']['same_checks'] and r['comparison']['xy_shift_m']>0],
        high_deficit_grew=[r['turn'] for r in pairs if r['margin_m'][0]<0 and r['comparison']['wrist_margin_delta_m'][0]<0])
    return dict(run=root.name,summary=summary,rows=rows,scope='Identical checks are not identical observations. Geometry may change. No interpretation of intent or global feasibility.')

if __name__=='__main__':
    report=review(Path(sys.argv[1]))
    Path('deltas.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(report['summary'])
    for row in [r for r in report['rows'] if r.get('comparison')][-5:]:
        print(row['turn'],row['xy'],row['edge_m'][0],row['margin_m'][0],row['comparison']['same_checks'])
