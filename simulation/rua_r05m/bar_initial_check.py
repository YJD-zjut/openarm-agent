"""New object initialization and observation check; no action/model requests."""
import json
import os
from pathlib import Path
from rua_r05m.semantic_bar_trial import BarTask
from rua_r05m.semantic_trial import SemanticTask


def main():
    old=SemanticTask(semantic_port=0)
    new=BarTask(semantic_port=0)
    a,b=old.setup(),new.setup()
    keys={k for k in set(a[0])|set(b[0])if a[0].get(k)!=b[0].get(k)}
    assert keys=={'case','objects','shapes09'},keys
    assert b[0]['case']=='R05N04-'+a[0]['case'].split('-',1)[1]
    assert a[1]==b[1] and a[3]==b[3] and old.system==new.system
    assert old.sim_class is new.sim_class
    sim=new.sim_class(b[0])
    new.started(sim)
    try:
        snapshot=sim.get_robot_snapshot()
        sim.current(snapshot['snapshot_id'])
        assert not sim.locked and not sim.ops
        result=dict(run_id=sim.run.name,config=b[0],goal=b[2],changed_config_keys=sorted(keys),
            original_body_tools_system_and_protections_preserved=True,
            snapshot=snapshot,visible_patch_counts={k:len(v) for k,v in sim.views.items()},
            sam_requests=0,vlm_requests=0,action_requests=0,
            scope='Only original450 initialization substeps and current dual capture. Physical dimensions are developer fixture metadata, not added to the natural task. Initialization does not prove grasp feasibility or visibility/semantic recognition.')
        Path(os.environ['R04_OUTPUT'],'initial.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(dict(run_id=sim.run.name,changed_config_keys=sorted(keys),
            visible_patch_counts=result['visible_patch_counts'],goal=b[2]),ensure_ascii=False),flush=True)
    finally:sim.close()


if __name__=='__main__':main()
