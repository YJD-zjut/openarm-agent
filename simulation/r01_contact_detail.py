"""Restore only the 3501 K negative. No stepping."""
from pathlib import Path
import numpy as np,json
from libero.libero.envs import OffScreenRenderEnv
d=json.loads(Path('../../R01/lift08/release/3501-0.json').read_text())
env=OffScreenRenderEnv(bddl_file_name=str(Path('runs/cross14/3501/task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
    env.seed(101);env.reset();s=env.sim;m=s.model
    x=np.array(d['preview']['options'][0]['contact_m'])
    for l in (Path('runs')/d['run']/'evaluation/trace.jsonl').read_text().splitlines():
        t=json.loads(l)
        if t['step']<50:continue
        s.set_state_from_flattened(np.array(t['state']));s.forward()
        pairs=[]
        for c in s.data.contact[:s.data.ncon]:
            ids=[c.geom1,c.geom2]
            names=[m.body_id2name(m.geom_bodyid[g]) for g in ids]
            if 'ketchup_1_main' in names and any((n or '').startswith('gripper') for n in names):
                pairs.append(dict(body=names,geom=[m.geom_id2name(g) for g in ids],distance_mm=1000*c.dist))
        print(json.dumps(dict(step=t['step'],contacts=pairs,err_mm=((s.data.get_site_xpos('gripper0_grip_site')-x)*1000).tolist())))
finally:env.close()
