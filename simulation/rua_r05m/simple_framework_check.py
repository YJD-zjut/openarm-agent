"""Check the new simple fixture without running the Agent or task actions."""
import json
import os
from pathlib import Path

import numpy as np
from model import make
from rua_r05m.simple_framework import SimpleFramework
from rua_r05m.views_trial import ResearchViews


def main():
    out=Path(os.environ['R04_OUTPUT'])
    old=ResearchViews('R05N01',semantic_port=19148);new=SimpleFramework(semantic_port=19148)
    a,b=old.setup(),new.setup()
    assert a[1:]==b[1:] and old.system==new.system
    assert set(k for k in a[0] if a[0][k]!=b[0][k])=={'objects','shapes09','case'}
    assert b[0]['objects']==a[0]['objects'][:1] and b[0]['shapes09']==a[0]['shapes09'][:1]
    original=make(a[0]);sim=new.sim_class(b[0]);new.started(sim)
    try:
        assert len(sim.cfg['objects'])==1
        for field in ('actuator_ctrlrange','actuator_gear','actuator_gainprm','actuator_biasprm','jnt_range'):
            aa,bb=getattr(original,field),getattr(sim.m,field)
            assert np.array_equal(aa[:len(bb)],bb),field
        assert np.array_equal(original.opt.gravity,sim.m.opt.gravity)
        count=0
        for i in range(sim.m.ngeom):
            name=sim.m.geom(i).name
            if name.startswith('block'):continue
            j=original.geom(name).id
            for field in ('geom_size','geom_pos','geom_quat','geom_contype','geom_conaffinity','geom_friction','geom_rgba'):
                assert np.array_equal(getattr(original,field)[j],getattr(sim.m,field)[i]),(name,field)
            count+=1
        initial=float(sim.d.time);q=sim.d.qpos.copy();v=sim.d.qvel.copy();u=sim.d.ctrl.copy()
        snapshot=sim.get_robot_snapshot()
        assert sim.d.time==initial and not sim.ops and not sim.locked
        for x,y in ((q,sim.d.qpos),(v,sim.d.qvel),(u,sim.d.ctrl)):assert np.array_equal(x,y)
        for sid,camera in sim.cameras_by_id:
            assert sid==sim.snap
        for camera,(rgb,depth,transform) in sim.frames.items():
            from PIL import Image
            Image.fromarray(rgb).save(out/(camera+'.png'))
        result=dict(contributor='Monitor',run=sim.run.name,case='R05F01-hold',config=b[0],
            original_prompt=b[2],original_tools_system_budget_preserved=True,
            original_actuator_joint_gravity_and_static_geometries_preserved=count,
            initialization_sim_s=initial,snapshot=snapshot,language_requests=0,task_actions=0,
            scope='New single-object fixture, native initialization and original observation only. '
                  'No reachable/grasp success or autonomous benefit claim. Original crowded scenes, '
                  'unknown runs and scores untouched; safety/controller unchanged.')
        (out/'audit.json').write_text(json.dumps(result,indent=2));print('single-target framework fixture initialized with original task/tools/controller/protection')
    finally:sim.close()


if __name__=='__main__':main()
