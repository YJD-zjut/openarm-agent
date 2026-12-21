"""Post-run physical readback, never a policy dependency."""
import json,math,sys
from r04a_transfer_score import read,SIDE


def check(tag):
    p,meta,samples,loads,frames=read(tag)
    controls=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    if tag not in ('R04S143','R04S144'):
        assert frames[:90]==read('R04S141')[-1][:90]
    out=[]
    for c,s in zip(controls,[r for r in samples if r['terminal']],strict=True):
        if c['start']==0:continue
        n=c['end']
        o=s['objects']['19']
        point=c['cmd'].get('xyz')
        out.append(dict(n=n,cmd=c['cmd'],error=c['error'],tcp=s['tcp'],
                delta_mm=None if not point else 1000*math.dist(point,s['tcp']),
                links=o['links'],sides=sorted({SIDE[g] for g,b,ok in s['fingers'] if b==19 and ok}),
                clearance_mm=o['clearance']*1000,hand_table_N=loads[n*25-1]['solve_z_N'][:2]))
    return dict(meta=meta,segments=out)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([check(t) for t in sys.argv[1:]],indent=2))
