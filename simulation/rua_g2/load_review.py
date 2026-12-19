"""Offline time histories. No task grades are inferred from instantaneous contacts."""
from itertools import groupby
import gzip, json, sys
from pathlib import Path
import numpy as np
from model import WS,read
from evaluate import evaluate
from rua_g2.clearance import archived
from rua_f.loads import channels


def evidence(rows):
    t = np.array([r['solve_s'] for r in rows])
    dt = np.array([r['post_s'] for r in rows])-t
    if (not np.isfinite(t).all() or not np.all(dt>0) or
        not np.array_equal(t[1:],np.array([r['post_s'] for r in rows[:-1]]))):
        raise ValueError('solve discontinuity')
    forces = np.array([channels(r,[0,0,1]) for r in rows])
    if forces.shape!=(len(t),4) or not np.isfinite(forces).all():
        raise ValueError('unknown channel')
    hand,table,other,_ = forces.T
    xyz = np.array([r['xyz_m'] for r in rows])
    ramp = (hand>0)&(table==0)&(other==0)
    runs = [sum(1 for _ in seq) for active,seq in groupby(ramp) if active]
    return dict(samples=len(t),start_s=t[0],end_s=t[-1]+dt[-1],rise_mm=1000*(xyz[-1,2]-xyz[0,2]),
                peak_above_start_mm=1000*(xyz[:,2].max()-xyz[0,2]),
                drift_mm=1000*max(np.linalg.norm(xyz-xyz[0],axis=1)),
                longest_hand_up_without_other_vertical_reaction=max(runs,default=0),
                hand_and_table_samples=int(sum((hand!=0)&(table!=0))),
                hand_vertical_Ns=float(hand@dt),table_vertical_Ns=float(table@dt),
                other_vertical_Ns=float(other@dt),table_positive=int(sum(table>0)),
                any_pad_geometry=int(sum(any(c['role']=='hand' for c in r['contacts']) for r in rows)))


def review(p):
    obj = evaluate(p)['objects'][0]
    stages = read(p/'stages.json')
    with gzip.open(p/'solve.jsonl.gz') as f:
        rows = [r for r in map(json.loads,f) if r['target']=='block0']
    if any(r['run']!=p.name for r in rows):
        raise ValueError('wrong run')
    result = dict(run=p.name,strict=obj,whole=evidence(rows),post_release=None,post_q100Hz_separation_lower_bound=archived(p))
    releases = [x for x in stages if x['label']=='release' and 'finished_time' in x]
    if releases:
        end = releases[-1]['finished_time']
        post = [r for r in rows if r['solve_s']>=end]
        if post:
            result.update(post_release=evidence(post),
                          tcp_vertical_mm=1000*(post[-1]['tcp_m'][2]-post[0]['tcp_m'][2]))
    if (p/'sweep.jsonl.gz').exists():
        with gzip.open(p/'sweep.jsonl.gz') as f:
            labels = json.loads(next(f))
            x = np.asarray(list(map(json.loads,f)))
        if not np.array_equal(x[:,0],[r['solve_s'] for r in rows]) or not np.isfinite(x).all():
            raise ValueError('unpaired sweep')
        def gaps(a):
            return {k:float(np.min(a[:,[j+1 for j,(_,n) in enumerate(labels) if n==k]]))*1000
                    for k in sorted({n for _,n in labels})}
        result["distance_warning"]="Exact zero also occurs for separated meshes. Do not infer contact from this field."
        result.update(raw_mj_distance_min_mm=gaps(x))
        if result['post_release']:
            result["raw_post_mj_distance_min_mm"]=gaps(x[x[:,0]>=end])
    return result


if __name__=='__main__':
    root=WS/'FM-01'
    for tag in sys.argv[1:]:
        p=root/'runs'/read(root/'ledger.json')[tag]['folder'] if len(tag)==3 else Path(tag)
        print(json.dumps(review(p),allow_nan=False))
