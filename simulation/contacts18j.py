"""Independent evaluator, never part of control."""
from oracle13 import *
from natural18j import directory
import sys
for file in sys.argv[1:]:
 for a in map(json.loads,open(file)):
    if a["key"] not in ("J","J3","J4","J5","P4") or not a["motion"] or a["motion"][0]["name"]!="execute_grasp_attempt":continue
    path=directory(a["key"])/"task.bddl"
    env=OffScreenRenderEnv(bddl_file_name=str(path.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();e=env.env
        t=[];m=e.sim.model
        for l in (Path('runs')/a['run']/'evaluation/trace.jsonl').read_text().splitlines():
            r=json.loads(l)
            if r['step']<a['motion'][0]['step']:continue
            env.set_init_state(np.array(r['state']))
            b,j=[e.sim.data.body_xpos[e.obj_body_id[n]].copy() for n in ("basket_1","orange_juice_1" if a["key"].startswith("J") else "chocolate_pudding_1")]
            pairs=set()
            for co in e.sim.data.contact[:e.sim.data.ncon]:
                names=sorted(m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (co.geom1,co.geom2))
                if any('basket' in n for n in names):pairs.add(tuple(names))
            t.append([r['step'],round(1000*np.linalg.norm(b[:2]-a['objects']['basket_1']['start'][:2]),2),round(1000*np.linalg.norm(b[:2]-j[:2]),2),bool(env.check_success()),sorted(pairs),round(1000*j[2],1)])
        print('MOV',json.dumps(dict(run=a['run'],group=a['group'],key=a['key'],trace=t)),flush=True)
    finally:env.close()
