"""Read-only diagnostic. Intercept XML before simulator initialization."""
from pathlib import Path
import json
import numpy as np
import mujoco as mj
from unittest.mock import patch
from libero.libero.envs import OffScreenRenderEnv
from robosuite.utils.binding_utils import MjSim


class Compiled(Exception):
    pass


def compile_only(xml):
    raise Compiled(mj.MjModel.from_xml_string(xml))


def inspect(scene, run):
    with patch.object(MjSim, 'from_xml_string', side_effect=compile_only):
        try:
            OffScreenRenderEnv(bddl_file_name=str(Path('runs/cross14',scene,'task.bddl').resolve()),
                               camera_heights=384,camera_widths=384,camera_depths=True)
        except Compiled as result:
            model = result.args[0]
    print(scene, model.nq, model.nv, model.opt.timestep, 'margin/gap',
          *[np.unique(x) for x in (model.geom_margin,model.geom_gap,model.pair_margin,model.pair_gap)])
    for j in range(model.njnt):
        if model.jnt_limited[j]:
            print(model.joint(j).name,model.jnt_range[j])
    print("ctrl",model.actuator_ctrlrange.tolist(),"force",model.actuator_forcerange.tolist())
    data = mj.MjData(model)
    counts = {}
    for line in (Path('runs')/run/'evaluation/trace.jsonl').read_text().splitlines():
        state = np.array(json.loads(line)['state'])
        assert len(state)==1+model.nq+model.nv
        data.time = state[0]
        data.qpos[:] = state[1:1+model.nq]
        data.qvel[:] = state[1+model.nq:]
        mj.mj_forward(model,data)
        for i,c in enumerate(data.contact):
            names = tuple(model.body(model.geom_bodyid[g]).name for g in c.geom)
            key = (*names, 'active' if c.efc_address>=0 else 'inactive')
            stats = counts.setdefault(key,[0,float('inf'),0])
            stats[0]+=1
            stats[1]=min(stats[1],c.dist)
            if c.efc_address>=0:
                force=np.zeros(6)
                mj.mj_contactForce(model,data,i,force)
                stats[2]=max(stats[2],force[0])
    for pair,stats in counts.items():
        print(pair,stats)


if __name__=='__main__':
    print(mj.__version__)
    for scene,run in [('3302','72039184ead44e6c8b769a27249337d3'),
                      ('3501',json.loads(Path('../../R01/lift08/release/3501-0.json').read_text())['run'])]:
        inspect(scene,run)
