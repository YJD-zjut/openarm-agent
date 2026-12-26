"""Measured hand displacement from release-control end, not first table contact.

Offline evidence only. No object identity, task success or learning labels.
"""
import json
import math
from pathlib import Path
import sys
from hashlib import sha256
from rua_r05.exchanges import panda, unique


def measure(events, rows):
    if not rows or any(b['time']<a['time'] for a,b in zip(rows,rows[1:])):
        raise ValueError('missing or unordered samples')
    boundaries=unique([e for e in events if e['kind']=='boundary'],'execution')
    final=rows[-1]
    if not final['terminal']:raise ValueError('missing final measured terminal')
    result=[]
    available={r['key'][0] for r in rows}
    for e in events:
        if e['kind']!='dispatch' or e['cmd'].get('grip')!=-1 or e['execution'] not in available:
            continue
        key=e['execution'];proof=boundaries.get(key,{}).get('proof',{})
        if proof.get('status')!='segment_finished':
            result.append(dict(execution=key,measured_displacement=None,reason='release not confirmed finished'))
            continue
        terminal=[r for r in rows if r['key'][0]==key and r['terminal']]
        if len(terminal)!=1:raise ValueError('missing or duplicate release terminal')
        start=terminal[0]
        if final['time']<start['time']:raise ValueError('terminal before anchor')
        for r in (start,final):
            if len(r['tcp'])!=3 or not all(math.isfinite(x) for x in r['tcp']):
                raise ValueError('nonfinite or malformed TCP')
        delta=[b-a for a,b in zip(start['tcp'],final['tcp'])]
        after=rows[rows.index(start):]
        if any(len(r['tcp'])!=3 or not all(math.isfinite(x) for x in r['tcp']) for r in after):
            raise ValueError('invalid intervening TCP')
        peak=max(after,key=lambda r:math.dist(start['tcp'],r['tcp']))
        result.append(dict(execution=key,release_end_s=start['time'],final_s=final['time'],
            reference='actual release-control terminal sample',release_tcp_m=start['tcp'],
            final_tcp_m=final['tcp'],delta_world_m=delta,distance_m=math.dist(start['tcp'],final['tcp']),
            maximum_sampled_displacement=dict(distance_m=math.dist(start['tcp'],peak['tcp']),
                time_s=peak['time'],tcp_m=peak['tcp'],key=peak['key'])))
    return dict(releases=result,scope='Measured TCP endpoints only, within supplied sample window. Not first no-finger/table time; not path length, free-space clearance, object release success, target identity, withdrawal safety or a task/learning label.')


if __name__=='__main__':
    root=Path(sys.argv[1])
    read=lambda p:[json.loads(x) for x in p.read_bytes().splitlines()]
    ledger=next(root.glob('?'*32+'.jsonl'));events=read(ledger)
    audits=root/'control/audit.jsonl';samples=root/'evaluation/a11.jsonl'
    # Deterministic witnesses have physical receipts but no model requests.
    # Audit their physical chain without fabricating native exchange evidence.
    panda(events,read(audits))
    result=measure(events,read(samples))
    result['sources_sha256']={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest()
                             for p in (ledger,audits,samples)}
    print(json.dumps(result,indent=2,allow_nan=False))
