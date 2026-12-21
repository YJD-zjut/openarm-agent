"""Frozen qpos only. Run each compiler in a fresh interpreter. No mj_step."""
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import sys

import numpy as np

version = sys.argv[1]
if version == '3.17.0':
    sys.path.insert(0, str(Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources/mj/py317'))
from backend import make, mj, pose, fk, Planner, contact_name

assert mj.mj_versionString() == mj.__version__ == version
p = Path(sys.argv[2])
read = lambda name: json.loads((p/(name+'.json')).read_bytes())
q = read('window')['T1']
a = read('layout')['block0']
with gzip.open(p/'solve.jsonl.gz') as log:
    truth, = [r for r in map(json.loads,log) if r['target']=='block0' and r['solve_s']==q['t']]
gaps = [c['gap_m']*1000 for c in truth['contacts'] if c['role']=='table']


def query(compared):
    m = make(read('config'))
    opt = m.opt
    if hasattr(mj.mjtEnableBit, 'mjENBL_MULTICCD'):
        bit = int(mj.mjtEnableBit.mjENBL_MULTICCD)
        if compared:
            opt.enableflags ^= bit
        multi = bool(opt.enableflags & bit)
    else:
        bit = int(mj.mjtDisableBit.mjDSBL_MULTICCD)
        if compared:
            opt.disableflags ^= bit
        multi = not bool(opt.disableflags & bit)
    d = mj.MjData(m)
    d.qpos[:] = q['qpos']
    mj.mj_forward(m,d)
    tab, cyl = (d.geom(n) for n in ('front_table','block0'))
    assert m.geom('block0').type == mj.mjtGeom.mjGEOM_CYLINDER
    assert m.geom('front_table').type == mj.mjtGeom.mjGEOM_BOX
    table_half = m.geom('front_table').size
    r,h,_ = m.geom('block0').size
    rot = tab.xmat.reshape(3,3)
    local = rot.T @ (cyl.xpos-tab.xpos)
    # Sufficient for the extremal point to project onto the finite top face.
    assert all(abs(local[:2])+np.hypot(r,h) < table_half[:2]) and local[2]>0
    dot = abs(rot[:,2] @ cyl.xmat.reshape(3,3)[:,2])
    analytic = 1000*(local[2]-table_half[2]-h*dot-r*np.sqrt(max(0.,1-dot**2)))
    geom = np.r_[cyl.xpos,cyl.xmat,r,h,tab.xpos,tab.xmat,table_half]
    contacts = [float(c.dist*1000) for c in d.contact
                if {contact_name(m,g) for g in c.geom}=={'block0','front_table'}]
    planner=Planner(m)
    planner.allowed='block0'
    planner.support=True
    b=d.body('object0')
    planner.payload=(a,np.linalg.inv(fk(d))@pose(b.xpos,b.xmat.reshape(3,3)))
    issues={key:planner.check(d,[d.qpos[9:16],target]) for key,target in
            [('zero',d.qpos[9:16]),('return',read('stages')[0]['q_goal'])]}
    return dict(version=version,variant='toggle_multiccd' if compared else 'default',multi=multi,
                opt=[opt.enableflags,opt.disableflags,opt.ccd_tolerance,opt.ccd_iterations],
                qpos_sha256=sha256(d.qpos.tobytes()).hexdigest(),
                geom_sha256=sha256(geom.tobytes()).hexdigest(),pose_and_size=geom.tolist(),
                capture=q['t'],archived_mm=gaps,analytic_mm=analytic,collision_mm=contacts,planner_m=issues)


out=Path(os.environ['R04_OUTPUT'])
for variant in (False,True):
    result=query(variant)
    print(version,result['variant'],result['multi'],result['opt'],result['geom_sha256'][:10],
          result['archived_mm'],result['analytic_mm'],result['collision_mm'],result['planner_m'])
    (out/(result['variant']+'.json')).write_text(json.dumps(result,allow_nan=False,indent=2))
