"""Offline evaluation, 50mm cube from r03e_boxes.layout R04E/G, no truth returned."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r04a.panda_files import archive

def xyz(r):return np.array(r['objects']['19']['xyz'])
def tools(w):
    return {m['tool_call_id']:json.loads(m['content']) for m in w['messages'] if m['role']=='tool'}
for tag in ('233','234'):
    p=Path(sys.argv[1])/'r03c_data'/('R04S'+tag)
    files,n,wire,data=archive(p)
    raw=(p/'control/audit.jsonl').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==files['control/audit.jsonl']
    audit=list(map(json.loads,raw.splitlines()))
    a=data('a11.jsonl')
    a=a[next(i for i,r in enumerate(a) if r['terminal']):]
    print(tag,[(r['start'],r['end'],r['receipt']['status']) for r in audit])
    for r in audit:
        assert r['scans']==25*(r['end']-r['start'])
    if tag=='233':
        for turn in (19,20):
            c=json.loads((p/f'{turn}.response').read_bytes())['choices'][0]['message']['tool_calls']
            assert len(c)==1
            r=tools(wire(turn+1))[c[0]['id']]
            print(turn,c[0]['function'],r.get('status'),r.get('reason'),r.get('execution'))
        first=next(r for r in a if xyz(r)[2]-xyz(a[0])[2]>.03)
        print('from first rise mm',1000*(xyz(a[-1])-xyz(first)))
        h=[]
        for r in reversed(a):
            obj=r['objects']['19']
            if set(obj['links'])!={1} or any(b==19 for g,b,*_ in r['fingers']):break
            h.append(r)
        print('final table only s',h[0]['time']-h[-1]['time'],'drift mm',max(np.linalg.norm(xyz(r)-xyz(h[-1])) for r in h)*1000,
              'end anchor mm',max(np.linalg.norm(xyz(r)-xyz(h[0])) for r in h)*1000,
              'tcp mm',np.linalg.norm(np.subtract(h[0]['tcp'],h[-1]['tcp']))*1000)
        continue
    obs=tools(wire(6))
    for q in obs.values():
        if 'world_m' not in q:continue
        r=next(x for x in a if abs(x['time']-q['measured_sim_s'])<1e-7)
        local=Rotation.from_quat(np.roll(r['objects']['19']['quat'],-1)).inv().apply(q['world_m']-xyz(r))*1000
        print(q['query']['camera'],'world mm',np.array(q['world_m'])*1000,'cube local mm',local,
              'xy from center mm',np.linalg.norm(local[:2]),'signed box mm',max(abs(local))-25,
              '3x3 span mm',1000*q['depth_span_m'],'edge',q['edge_or_missing'])
    preview=next(q for q in obs.values() if q.get('ref')=='p2')
    print(preview['args'],preview['prediction']['end'],preview['prediction']['overlap_location'])
    r=next(x for x in a if any(b==19 for g,b,*_ in x['fingers']))
    print('first',r['time'],r['index'],r['tcp'],r['fingers'],[p[:6] for p in r['pairs'] if set(p[2:4])=={14,19}])
    stop=audit[-1]['receipt']
    assert stop['first']['sample']==r['index'] and stop['status']=='unknown'
    print('terminal',a[-1]['time'],'observed post-contact displacement mm',1000*(xyz(a[-1])-xyz(r)),
          'stop confirmed',stop['stop_confirmed'])
