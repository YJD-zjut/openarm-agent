"""Post-hoc evaluator-only extension. Never changes the archived success label."""
from audit18e import *
from fixtures18f import directory
from harvest18f import targets
for line in Path(sys.argv[1]).read_text().splitlines():
    row=json.loads(line)
    if not any(m['name']=='place_on_support' and m['status']=='motion_completed' for m in row['motion']):continue
    key=row['key'];p=R/row['run'];t=trace(p)
    assert t[-1]['u'][-1]==-1
    d=directory(key)
    env=OffScreenRenderEnv(bddl_file_name=str((d/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(d/'states.npy')[0])
        diff=0.
        for item in t:
            env.step(np.array(item['u']))
            diff=max(diff,float(abs(env.get_sim_state()-item['state']).max()))
        ok=bool(env.check_success())
        target=env.env.obj_body_id[targets[key[0]]]
        start=env.sim.data.body_xpos[target].copy()
        extra=[]
        for _ in range(20):
            env.step(np.r_[np.zeros(6),-1.])
            extra.append([bool(env.check_success()),float(1000*np.linalg.norm(env.sim.data.body_xpos[target]-start))])
        print('HOLD',json.dumps(dict(key=key,group=row['group'],run=p.name,max_diff=diff,at_end=ok,extra=extra)),flush=True)
    finally:env.close()
