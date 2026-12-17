"""Offline evaluation. Never imported by agent."""
from r03_fixed import inputs,rows
from pathlib import Path
import numpy as np,json,math
from r01_shadow import Static
def score():
    dirs=dict(inputs())
    for x in rows(Path('r03_data/pred.jsonl')):
        p=dirs[x['group']]
        a=next(r for r in rows(p/'control/audit.jsonl') if r['start']==x['start'] and r['cmd']==x['cmd'])
        trace=list(rows(p/'evaluation/trace.jsonl'))[a['start']:a['end']]
        pred=x.pop('pred',None)
        actual=[r for r in rows(p/'evaluation/a11.jsonl') if r['key'][0]==a['receipt']['execution']]
        palms=[r for r in actual if any(12 in z[2:4] for z in r['pairs'])]
        x.update(stop=a['receipt']['first'],palm=bool(palms),steps=len(trace))
        if pred:
            s=Static(p/'actual.xml')
            s.reset(s.d.qpos.copy())
            q=np.array(pred['joints'])
            qact=np.array([t['state'][1:8] for t in trace])
            positions=np.array([s.fk(j)[0] for j in qact])
            ref=np.array([s.fk(j)[0] for j in q])
            x.update(current=pred['current'],sweep=pred['peak'],end=pred['end'],seconds=pred['seconds'])
            if len(trace):
                dist=np.linalg.norm(positions[:,None]-ref[None,:],axis=2)
                x.update(tcp_nearest_peak_mm=float(dist.min(1).max()*1000),joint_nearest_peak_rad=float(np.linalg.norm(qact[:,None]-q[None,:],axis=2).min(1).max()),endpoint_mm=math.dist(positions[-1],x['cmd']['xyz'])*1000,peak_joint_speed_rad_s=float(abs(np.diff(np.vstack([q[0],qact]),axis=0)).max()/.05))
        yield x
if __name__=='__main__':
    for r in score():print(json.dumps(r))
