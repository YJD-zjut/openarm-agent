from oracle13 import *
e=OffScreenRenderEnv(bddl_file_name=str(Path(get_libero_path('bddl_files'))/(TASKS['D']+'.bddl')),camera_heights=384,camera_widths=384,camera_depths=True)
try:
    e.seed(101);e.reset()
    for f in sorted(Path('runs/transfer18b').glob('*/run.json')):
        row=json.loads(f.read_text());p=Path('runs')/row['run']
        a=report(e,p);assert a['logged']==a['official']
        t=list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
        a.update(key=f.parent.name,steps=len(t),last18=sum(x['success'] for x in t[-18:]))
        for c in row['calls']:
            if c['tool']=='execute_grasp_attempt':
                s=c['result']['after']['steps']
                e.set_init_state(np.array(t[s-1]['state']))
                a['lift_mm']={k:1000*(float(e.sim.data.body_xpos[v,2])-a['objects'][k]['start'][2]) for k,v in e.env.obj_body_id.items()}
        print('AUDIT',json.dumps(a))
finally:e.close()
