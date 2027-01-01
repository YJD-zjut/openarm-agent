"""Offline only. Compare two sealed, independently generated relocation attempts."""
import json
from pathlib import Path
import numpy as np
from rua_r08m.effects import read,solve


def report():
    runs=[read(Path('rua_r08f',f'OF{n}','report.json')) for n in (207,210)]
    paths=[Path('runs',d['run']) for d in runs]
    t=[x['steering']['input_s'] for x in runs]
    assert t[0]==t[1]
    assert all(r['termination']=='stop' and not r['controller_isolated'] for r in runs)
    summary=dict(same_first_wire=runs[0]['history'][0]['sha256']==runs[1]['history'][0]['sha256'])
    stages=[read(p/'stages.json')[0] for p in paths]
    summary['same_first_approach']=all(stages[0][k]==stages[1][k] for k in
                                      ('initial_time','initial_tcp','q_goal','duration_ms','slide_goal','retiming'))
    with np.load(paths[0]/'physics.npz') as a,np.load(paths[1]/'physics.npz') as b:
        n=int((a['time']<=t[0]+1e-9).sum())
        summary['matched_rows']=n
        summary['identical_samples']={k:np.array_equal(a[k][:n],b[k][:n]) for k in a.files}
        assert a['time'][n-1]==t[0] and all(summary['identical_samples'].values())
    for r,p in zip(runs,paths):
        g=solve(p)['block0']
        st=r['steering']
        stop=st['stop']
        lo,hi=st['input_s'],stop['end_s']
        pts=np.array([row['tcp'] for row in g if lo-1e-9<=row['t']<=hi+1e-9])
        assert len(pts)==1+round((hi-lo)*1000)
        assert np.isclose(np.linalg.norm(pts[-1]-pts[0])*1000,stop['input_to_end_mm'])
        summary[r['job']]=dict(samples=len(pts),path_mm=float(np.linalg.norm(np.diff(pts,axis=0),axis=1).sum())*1000,
            farthest_mm=float(np.linalg.norm(pts-pts[0],axis=1).max())*1000,
            input_to_return_sim_ms=round(1000*(hi-lo)),input_to_return_wall_ms=st['input_to_rpc_end_ms'],
            input_to_next_motion_ms=st['input_to_next_motion_ms'],**stop)
    return summary


if __name__=='__main__':
    print(json.dumps(report(),indent=1,allow_nan=False))
