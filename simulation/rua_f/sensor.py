"""No planner/agent access. One writer, fixed implicitfast model and free bodies."""
import gzip
import json
import numpy as np
from model import mj
from plan import PADS,fk
from rua_f.loads import record,channels


class Observer:
    def _integrate(self):
        m,d=self.m,self.d
        if not hasattr(self,'_audit'):
            if m.opt.integrator!=mj.mjtIntegrator.mjINT_IMPLICITFAST or mj.__version__!='3.6.0':
                raise ValueError("unverified solve phase")
            self._roles={int(m.geom(n).bodyid[0]):'hand' for n in PADS}
            self._roles[int(m.geom('front_table').bodyid[0])]='table'
            self._audit=gzip.open(self.run/'solve.jsonl.gz','wt',compresslevel=2)
        t=float(d.time)
        before=d.qvel.copy()
        super()._integrate()
        for k,key in enumerate(self.layout):
            body=m.body('object'+str(k))
            v=int(body.dofadr[0])
            row=record(mj,m,d,{body.id},self._roles,key,t)
            a=channels(row,[0,0,1])
            row.update(run=self.run.name,post_s=float(d.time),
                       stage=self.stages[-1]['label'] if self.stages else 'init',
                       xyz_m=d.xpos[body.id].tolist(),tcp_m=fk(d)[:3,3].tolist(),
                       slides_m=d.qpos[16:18].tolist(),mass_kg=float(body.mass[0]),
                       z_pre_m_s=float(before[v+2]),z_post_m_s=float(d.qvel[v+2]),
                       net_z_residual_N=float(body.mass[0]*((d.qvel[v+2]-before[v+2])/m.opt.timestep-m.opt.gravity[2])-sum(a[:3])))
            print(json.dumps(row,allow_nan=False,separators=(',',':')),file=self._audit)

    def close(self):
        self._audit.close()
        super().close()
