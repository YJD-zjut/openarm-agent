"""Passive, no robot action. Compare independent default and multiple-contact scenes."""
import os,json
from pathlib import Path
import numpy as np
from backend import make,mj,contact_name
from model import axes,table,half
from rua_e.tasks import task
out=Path(os.environ['R04_OUTPUT'])
for key in ('E01','E03'):
    cfg=task(key,'hold')[0]
    for multi in (False,True):
        m=make(cfg)
        assert mj.__version__=='3.6.0' and m.opt.timestep==.001
        bit=int(mj.mjtEnableBit.mjENBL_MULTICCD)
        assert not m.opt.enableflags & bit
        if multi:m.opt.enableflags |= bit
        d=mj.MjData(m)
        d.qpos[:18]=[0,0,0,1.57,0,0,0,.044,.044]*2
        d.ctrl[:]=d.qpos[np.r_[0:8,9:17]]
        mj.mj_forward(m,d)
        col=m.geom('block0')
        assert col.type==mj.mjtGeom.mjGEOM_CYLINDER
        r,h=col.size[:2]
        rows=[]
        for _ in range(9610):
            mj.mj_step(m,d)
            a=d.geom('block0')
            u=abs(a.xmat.reshape(3,3)[:,2]@axes[:,2])
            gap=(a.xpos-table)@axes[:,2]-half[2]-h*u-r*np.sqrt(max(0.,1-u*u))
            pairs=[(i,c) for i,c in enumerate(d.contact) if col.id in c.geom]
            normal=0.
            for i,c in pairs:
                assert m.geom('front_table').id in c.geom
                wrench=np.empty(6)
                mj.mj_contactForce(m,d,i,wrench)
                normal+=wrench[0]
            rows.append([d.time-m.opt.timestep,*a.xpos,gap,len(pairs),normal])
        x=np.array(rows)
        np.savetxt(out/f'{key}-{int(multi)}.tsv',x,header='solve_s xyz_m support_gap_m ncontact sum_normal_N')
        dx=np.linalg.norm(x[450:,1:4]-x[450,1:4],axis=1)
        print(key,multi,'gap .45/max mm',x[450,4]*1000,x[450:,4].min()*1000,
              'count,force med',np.median(x[450:,5:],axis=0),'max drift mm',dx.max()*1000,flush=True)
