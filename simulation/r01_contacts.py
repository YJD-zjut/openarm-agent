"""After process exit only. Check all sampled contacts with Panda or gripper."""
import sys,json
from pathlib import Path
from libero.libero.envs import OffScreenRenderEnv
p=Path(sys.argv[1])
f=Path('runs/cross14')/str(json.loads((p/'config.json').read_text())['fixture14'])
env=OffScreenRenderEnv(bddl_file_name=str((f/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
    import numpy as np
    env.seed(101);env.reset()
    sim=env.sim;m=sim.model
    seen={}
    for line in (p/'evaluation/trace.jsonl').read_text().splitlines():
        v=json.loads(line)
        sim.set_state_from_flattened(np.asarray(v['state']));sim.forward()
        for c in sim.data.contact[:sim.data.ncon]:
            pair=tuple(sorted(m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)))
            if any(n.startswith(('robot','gripper')) for n in pair):
                seen.setdefault(str(pair),set()).add(v['step'])
    print(json.dumps(dict(run=p.name,steps=v['step'],contacts={k:sorted(x) for k,x in seen.items()})))
finally:env.close()
