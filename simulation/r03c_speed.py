import gzip,json,math
from pathlib import Path
def measure(tag):
    root=Path('r03c_data')/tag
    records=list(map(json.loads,gzip.open(root/'a11.jsonl.gz')))
    commands=json.loads(root.with_suffix('.json').read_bytes())['commands']
    end=[i for i,r in enumerate(records) if r['terminal']]
    assert len(commands)==len(end)
    i=end[-2]
    a,b=records[i-1:i+1]
    dt=b['time']-a['time']
    assert abs(dt-.002)<1e-8
    goal=commands[-2]['cmd']['xyz']
    v=[1000*(y-x)/dt for x,y in zip(a['tcp'],b['tcp'])]
    errs=[1000*math.dist(goal,r['tcp']) for r in records[i:]]
    print(tag,'approach_mm_s',round(math.hypot(*v),2),'vz',round(v[2],2),
          'goal_mm_start_peak_end',*[round(x,3) for x in (errs[0],max(errs),errs[-1])],
          'net_mm',round(1000*math.dist(b['tcp'],records[-1]['tcp']),3))
    return [r['cmd'] for r in commands]
if __name__=='__main__':
    measure('C15')
    old=measure('C17-old')
    assert old==measure('C17-pd')
def boundary(tag):
    import mujoco as mj,numpy as np,hashlib
    p=Path('r03c_data')
    raw=Path(json.loads((p/'inventory.json').read_bytes())[tag]['root'])/'actual.xml'
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==json.loads((p/tag/'files.json').read_bytes())['actual.xml']
    m=mj.MjModel.from_xml_path(str(raw))
    d=mj.MjData(m)
    i=json.loads((p/(tag+'.json')).read_bytes())['commands'][-2]['end']
    x=json.loads((p/tag/'evaluation/trace.jsonl').read_bytes().splitlines()[i-1])['state']
    assert len(x)==1+m.nq+m.nv
    d.qpos[:]=x[1:m.nq+1]
    d.qvel[:]=x[m.nq+1:]
    mj.mj_forward(m,d)
    J=np.empty((3,m.nv))
    mj.mj_jacSite(m,d,J,None,m.site('gripper0_grip_site').id)
    print(tag,'boundary Jacobian mm/s',np.round(1000*J@d.qvel,3))
if __name__=='__main__':
    for k in ('C15','C17-old','C17-pd'):boundary(k)
