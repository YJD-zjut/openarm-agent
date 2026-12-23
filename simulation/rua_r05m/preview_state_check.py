"""Probe hidden preview state across success and error, no task dispatch."""
import json
import os
from pathlib import Path
from rua_r05m.simple_framework import SimpleFramework


def height(s):
    return dict(present='grasp_height' in vars(s), value=getattr(s,'grasp_height',None))


def main():
    policy=SimpleFramework(semantic_port=19150)
    cfg,_,_,_=policy.setup()
    sim=policy.sim_class(cfg)
    policy.started(sim)
    try:
        sim.get_robot_snapshot()
        sim.inspect_scene()
        assert sim.views['d415']
        initial=height(sim)
        before=(sim.d.time,sim.snap,sim.locked,len(sim.ops),sim.d.qpos.tobytes(),sim.d.ctrl.tobytes())
        rows=[]
        for preset,index in [(False,0),(False,-1),(True,0),(True,-1)]:
            if preset:
                sim.grasp_height=.062
            else:
                vars(sim).pop('grasp_height',None)
            old=height(sim)
            try:
                result=sim.preview(sim.snap,'d415',index)
                status='returned'
                assert result['options'] and index==0
            except ValueError as exc:
                status=str(exc)
                assert index==-1 and status=='invalid_index'
            assert before==(sim.d.time,sim.snap,sim.locked,len(sim.ops),sim.d.qpos.tobytes(),sim.d.ctrl.tobytes())
            rows.append(dict(index=index,status=status,before=old,after=height(sim)))
        data=dict(run=sim.run.name,initial=initial,cases=rows,
                  changed=sum(r['before']!=r['after'] for r in rows),
                  scope='Preview state only. No close, release, or placement attempt.')
        Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(data,indent=2))
        print(data)
    finally:
        sim.close()


if __name__=='__main__':
    main()
