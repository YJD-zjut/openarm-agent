"""Paired action and state verification; archived traces only."""
from pathlib import Path
import math,json
from r03d_handoff_check import read

def compare(base,new):
    a,b=read(base),read(new)
    def one(tag,x):
        s=json.loads(Path('r03c_data',tag+'.json').read_bytes())
        close=next(c for c in s['commands'] if c['cmd']=={'grip':1})
        n=close['end']-close['receipt']['steps']
        r=x[1][close['end']]
        u=[json.loads(v)['u'] for v in x[0][n:close['end']]]
        assert len(u)==close['receipt']['steps'] and all(row[6]==1 for row in u)
        assert all(max(map(abs,row[:3]))<=.53 and max(map(abs,row[3:6]))<=.35 for row in u)
        return dict(tag=tag,prefix=n,drift_mm=1000*math.dist(r['eef'],x[1][n]['eef']),
            gap_mm=r['gap_m']*1000,opposed=r['contact_checks']['opposed_recent'],
            feedback_steps=sum(any(row[:6]) for row in u),first=close['receipt']['first'],
            t0=s['t0'],verdict=s['verdict'],steps=s['steps'])
    left,right=one(base,a),one(new,b)
    n=left['prefix']
    assert right['prefix']==n and a[0][:n]==b[0][:n]
    assert left['feedback_steps']==0 and right['feedback_steps']>0
    return [left,right]
if __name__=='__main__':
    print(json.dumps([compare(old,'D14-'+suffix) for old,suffix in
        [('D07-1','1'),('D07-2','2'),('C13-original','original')]],indent=2))
