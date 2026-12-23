"""Offline audit of paired physical prefixes. Never supplies online permission."""
import json,sys,math
from pathlib import Path
from r01_shadow import Static
from rua_r05.signal_history import check,one


def audit(source,roots):
    trace='evaluation/trace.jsonl'
    prefix=(source/trace).read_bytes().splitlines()[:47]
    check(len(prefix)==47,'prefix')
    out=[]
    for root,tag in zip(roots,('R05D113','R05D114'),strict=True):
        events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
        check(events[-1]['kind']=='end' and not events[-1]['unknown'],'unknown')
        check(one(e for e in events if e['kind']=='order_witness')['tag']==tag,'tag')
        sim=Static(root/'actual.xml')
        lines=(root/trace).read_bytes().splitlines()
        check(lines[:47]==prefix,'prefix')
        rows=list(map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()))
        segs=[]
        for seg in map(json.loads,(root/'control/audit.jsonl').read_bytes().splitlines()):
            ex=seg['receipt']['execution']
            if ex=='init':continue
            obs=[r for r in rows if r['key'][0]==ex]
            check(not seg['errors'] and seg['scans']==seg['width']*seg['receipt']['steps'] and obs[-1]['terminal'],'scope')
            check(len(obs)==seg['scans']+1 and not any(r['error'] for r in obs),'observations')
            rec=one(e['result'] for e in events if e['kind']=='receipt' and e['result'].get('execution')==ex)
            check(rec['steps']==seg['end'],'steps')
            contacts=[p[:4] for r in obs for p in r['pairs'] if any(b in sim.robot for b in p[2:4])]
            segs.append(dict(target=rec['resolved'],status=rec['status'],steps=seg['receipt']['steps'],
                    residual_mm=math.hypot(*rec['target_minus_actual_world_m'])*1000,
                    scans=seg['scans'],robot_pair_samples=len(contacts),first=contacts[:1]))
        check(len(lines)==10+sum(s['steps'] for s in segs),'accounting')
        out.append(dict(run=root.name,tag=tag,steps=len(lines),segments=segs))
    check(out[0]['segments'][-1]['target']==out[1]['segments'][-1]['target'],'target')
    return out

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1]),list(map(Path,sys.argv[2:]))),indent=2))
