"""Post-hoc physics only. No model input, no integration."""
import json
from pathlib import Path
import mujoco as mj
import numpy as np

def audit(run):
    folder=run/'evaluation'
    m=mj.MjModel.from_xml_path(str(run/'actual.xml'))
    d=mj.MjData(m)
    rows=list(map(json.loads,(folder/'a11.jsonl').read_text().splitlines()))
    closing=[r for r in rows if r['action']=='close']
    end=next(r for r in reversed(rows[:rows.index(closing[0])]) if r['terminal'])
    assert end['action']=='move'
    trace=list(map(json.loads,(folder/'trace.jsonl').read_text().splitlines()))
    t,=[r for r in trace if abs(r['state'][0]-end['time'])<1e-7]
    q=t['state']
    d.qpos[:]=q[1:1+m.nq]
    d.qvel[:]=q[1+m.nq:1+m.nq+m.nv]
    mj.mj_kinematics(m,d)
    mj.mj_comPos(m,d)
    s=m.site('gripper0_grip_site').id
    b=m.site_bodyid[s]
    p=d.xpos[b]+d.xmat[b].reshape(3,3)@m.site_pos[s]
    assert np.allclose(p,end['tcp'],atol=1e-8,rtol=0)
    jac=np.empty((3,m.nv))
    mj.mj_jac(m,d,jac,None,p,b)
    touch=next((r for r in closing if r['fingers']),None)
    return dict(run=run.name,step=t['step'],tcp_m=p.tolist(),v_mps=(jac@d.qvel).tolist(),
                first_touch_s=None if not touch else touch['time']-end['time'],
                closing_shift_mm={str(round(1000*(r['time']-end['time']))):((np.array(r['tcp'])-p)*1000).tolist()
                                  for r in closing if r['terminal'] or any(abs(r['time']-end['time']-a)<1e-6 for a in (.02,.05,.1,.2))},
                final_facts=closing[-1]['facts'])
print(json.dumps([audit(next(Path('runs').glob(prefix+'*'))) for prefix in ('5ea0ab19','f61836d1','8d06f329')],indent=2))
