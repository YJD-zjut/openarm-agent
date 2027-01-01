"""Post-run binding of generated options, main decisions and controller/loads.

Retained file bytes only. We attribute a solution to KDL only if it can be
matched uniquely by snapshot and yaw, never from 'seeded' flags or final effect.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from .episode_check import check


def audit(tag):
    base=Path(__file__).parent/('OF'+tag)
    h=json.loads((base/'report.json').read_bytes())
    d=Path('runs')/h['run']
    hashes={name:s for s,name in (v.split('  ',1) for v in (base/'originals.sha256').read_text().splitlines())}
    def source(name):
        p=d/name
        data=p.read_bytes()
        check(sha256(data).hexdigest()==hashes[str(p)],name)
        return json.loads(data)
    e=source('events.json')
    check(h['job']=='R08OF'+tag and h['termination']==e['termination'],'run')
    trials=source('candidates.json')
    offered={}
    for x in e['calls']:
        if not x['schema'] or x['tool']!='prepare_grasp_preview':continue
        turn=x['i']
        m=source(f'{turn}.response.json')['choices'][0]['message']
        f,=[a['function'] for a in m['tool_calls'] if a['id']==x['id']]
        a=json.loads(f['arguments'])
        check(f['name']==x['tool'],'tool')
        for row in x['result'].get('options',[]):
            pid=row['preview_id']
            check(pid not in offered,'preview reused')
            offered[pid]=dict(proposed=turn,sid=a['snapshot_id'],yaw=row['yaw_deg'],
                              camera=a['view'],index=a['index'])
    accepted=[]
    ops=source('operations.json')
    for y in ops:
        if y['tool']!='execute_grasp_attempt':continue
        pid=y['intent'].get('preview_id')
        if pid not in offered:
            check(y['status']!='completed','no bound preview')
            continue
        z=offered[pid]
        check(z['sid']==y['observation_before'],'stale')
        x,=[v for v in e['calls'] if v['result'].get('attempt_id')==y['attempt_id']]
        raw=source(f"{x['i']}.response.json")['choices'][0]['message']
        w,=[v for v in raw['tool_calls'] if v['id']==x['id']]
        check(w['function']['name']==y['tool'] and json.loads(w['function']['arguments'])==y['intent'],'intent')
        q=source(f"{x['i']}.request.json")
        check(x['i']>z['proposed'] and any(pid in v.get('content','') for v in q['messages']
              if v['role']=='tool' and isinstance(v.get('content'),str)),'not delivered')
        rows=[r for r in trials if r['snapshot_id']==z['sid']]
        hits=[r for r in rows if r['stage']=='clear' and r['yaw_deg']==z['yaw']]
        src=hits[0] if len(hits)==1 else {}
        name=src.get('source','native') if src else 'ambiguous'
        if name=='kdl':
            check(src['rejected']==[] and len(rows)>=64 and all(
                r['stage']!='clear' and 'source' not in r for r in rows[:64]),'native supplement')
        accepted.append(dict(**z,preview=pid,used=x['i'],attempt=y['attempt_id'],status=y['status'],
            matched=name,seed=src.get('proposal'),original_count=sum('source' not in r for r in rows),
            kdl_trials=sum(r.get('source')=='kdl' for r in rows),solutions_at_this_yaw=len(hits)))
    return dict(tag=tag,run=d.name,code=h['code'],state=e['termination'],adopted=accepted,
          kdl=Counter(r['stage'] for r in trials if r.get('source')=='kdl'),
          collision=source('collision.json') if (d/'collision.json').exists() else None,
          final_stage=ops[-1]['stages'][-1:] if ops else [],
          scope='Identity and seed provenance only. See report physical windows for actual object effects.')


if __name__=='__main__':
    print(json.dumps([audit(t) for t in sys.argv[1:]],indent=1,allow_nan=False))
