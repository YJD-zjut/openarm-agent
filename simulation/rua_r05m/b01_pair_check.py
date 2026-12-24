"""Compare native loaded path searches with/without optional diagnostics. No dynamics."""
from rua_r05m.b01 import *
from backend import TransportSearchFailure
from model import make
from plan import Planner,mj

run=Path.home()/'evorua-r05-a18/simulation/runs/d46bcd5e92ad4968915df00e522ba546'
a=json.loads((out.parent/'M04-B01A/audit.json').read_bytes())
trace=json.loads((out.parent/'M04-B01G/audit.json').read_bytes())
m=make(json.loads((run/'config.json').read_bytes()))
d=mj.MjData(m)
d.qpos[:]=a['qpos']
mj.mj_forward(m,d)
rows=[]
for xy in [[.4,.1],[.3,0],[.28,-.2]]:
    surface=table+axes[:,2]*half[2]
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    def probe(enabled):
        p=Planner(m)
        p.allowed='block0'
        p.payload=a['addr'],np.array(a['rel'])
        if enabled:p.explain_sweep=True
        log=[]
        sol=routes(m,d,fk(d)[:3,:3],np.array(xy),z,d.qpos[9:16],p,log,a['height'])
        return sol,log
    old,raw=probe(False)
    new,log=probe(True)
    assert raw==[{k:v for k,v in x.items() if k!='first_predicted_pair'} for x in log]
    assert not np.any(d.qpos!=a['qpos'])
    if old is not None:
        assert xy==[.28,-.2]
        np.testing.assert_array_equal(old,new)
        rows.append(dict(xy=xy,identical_waypoints=True))
        continue
    assert new is None
    ref,=[r for r in trace if r['xy']==xy and r['original_log']]
    assert ref['log']==raw
    summary=TransportSearchFailure(log).summary
    assert [r['pair_gap_m'] for r in summary.get('first_predicted_pairs',[])]==[
        x['bad'][0] for x in ref['checks'] if x['bad']]
    rows.append(dict(xy=xy,summary=summary))
print(rows)
(out/'audit.json').write_text(json.dumps(rows,indent=2))
