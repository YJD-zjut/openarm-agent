"""B-S06. Post hoc comparison only. Do not expose actual.xml world state to policy."""
import sys,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r04a_tracking import data,Static,geometry,predict,pixel_clouds,cKDTree,sweep_links
from r03f_evidence import events

def compare(tag):
    raw,t,a=data(tag)
    s=Static(raw/'actual.xml')
    slots=list(geometry(s))
    def state(step):
        return np.asarray(t[step-1]['state'][1:1+s.m.nq])
    def frames(q):
        s.reset(q)
        return [(s.d.geom_xpos[g].copy(),Rotation.from_matrix(s.d.geom_xmat[g].reshape(3,3))) for g,_,_ in slots]
    def distances(fr,plans):
        # Common phase by nearest TCP, not separately fitted per link.
        val=[]
        for (p,R),(x,Q) in zip(fr,plans):
            val.append([1000*np.linalg.norm(p-x),(R.inv()*Q).magnitude()])
        return np.array(val)
    group={}
    for sample in events(tag):
        if sample['kind']!='sample':continue
        k=sample['state']['steps']
        if k==len(t):continue
        if tag in ('R04S83','R04S92') and k!=44:continue
        ctrl=next(b for b in a if b['start']==k)
        end=ctrl['end']
        goal=ctrl['cmd']
        if tag=='R04S92':goal=a[-1]['cmd'];end=a[-1]['end']
        if 'xyz' not in goal:continue
        q=state(k)
        with np.load(raw/(str(sample['source_index'])+'.npz')) as z:packet=dict(z)
        assert np.allclose(packet['arm_q'],q[:7],rtol=0,atol=1e-9)
        pred=predict(raw/'actual.xml',packet,q[:7],goal)
        s.reset(q)
        tree=cKDTree(np.vstack(list(pixel_clouds(s,packet).values())))
        def series(states):
            prior={};rows=[]
            for ji in states:
                f=frames(ji)
                hits,prior=sweep_links(tree,s.m,s.d,slots,prior)
                rows.append((s.d.site_xpos[s.site].copy(),f,hits))
            return rows
        ik=series([np.r_[j,q[7:]] for j in pred['joints']])
        actual=series([state(i) for i in range(k,end+1)])
        phases=[int(np.argmin([np.linalg.norm(x-p) for p,_,_ in ik])) for x,_,_ in actual]
        errors=np.stack([distances(row[1],ik[j][1]) for row,j in zip(actual,phases)])
        group[k]=dict(goal=goal,end=end,phase=phases,complete=pred['end'] is not None,
           peaks={str(g):v.tolist() for (g,_,_),v in zip(slots,errors.max(axis=0))},
           tcp_mm=[float(np.linalg.norm(row[0]-ik[j][0])*1000) for row,j in zip(actual,phases)],
           plan=[v[2] for v in ik],actual=[v[2] for v in actual],stop=ctrl['error'])
    return dict(tag=tag,links={str(g):s.m.body(s.m.geom_bodyid[g]).name for g,_,_ in slots},segments=group)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([compare(k) for k in sys.argv[1:]],indent=1))
