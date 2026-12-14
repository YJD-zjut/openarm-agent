"""Independent post-run labels, never imported into actors."""
import sys
from oracle13 import *
R=Path('runs')
def read(p):return json.loads(p.read_text())
def trace(p):return list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
def inspect(e,f):
    d=read(f);p=R/d['run'];t=trace(p);a=report(e,p);assert a['official']==a['logged']
    g=f.parent.parent.name;k=f.parent.name
    def moves(step):
        e.set_init_state(np.array(t[step-1]['state']))
        return {n:(1000*(e.sim.data.body_xpos[v]-a['objects'][n]['start'])).round(3).tolist() for n,v in e.env.obj_body_id.items()}
    raw=read(p/'events.json') if (p/'events.json').exists() else d
    source=f.with_name('source.json')
    a.update(group=g,key=k,steps=len(t),motion=[],termination=raw.get('termination','fixed'),final=None)
    if source.exists():
        q=read(source);old=trace(R/q['run']);n=q['step']
        a.update(q=q,prefix_max=float(abs(np.array([x['state'] for x in t[:n]])-np.array([x['state'] for x in old[:n]])).max()) if len(t)>=n else None)
    if 'requests' in raw:
        h=read(p/'history.json');final=h[-1]
        if final['role']=='assistant':a['final']=final.get('content')
        req=[x for x in raw['requests'] if x.get('usage')]
        a.update(attempts=len(raw['requests']),requests=len(req),forced=sum('origin' in read(p/f'{j}.response.json') for j in range(len(raw['requests']))),
                 model_s=sum(x['s'] for x in req),wall_s=raw['wall_s'],tool_s=sum(x['s'] for x in raw['calls']),calls=len(raw['calls']),
                 tokens=sum(x['usage']['total_tokens'] for x in req),reasoning=sum((x['usage'].get('completion_tokens_details') or {}).get('reasoning_tokens',0) for x in req),
                 cached=sum((x['usage'].get('prompt_tokens_details') or {}).get('cached_tokens',0) for x in req))
    for j,c in enumerate(raw['calls']):
        r=c['result']
        if 'after' not in r or c['tool'] not in ('execute_grasp_attempt','place_on_support'):continue
        step=r['after']['steps'];m=moves(step)
        a['motion'].append(dict(call=j,request=c.get('i'),name=c['tool'],reason=r['reason'],status=r['status'],step=step,delta_mm=m,raised=[n for n,z in m.items() if z[2]>50]))
    print('AUDIT',json.dumps(a),flush=True)
if __name__=='__main__':
    env=OffScreenRenderEnv(bddl_file_name=str(Path(get_libero_path('bddl_files'))/(TASKS['D']+'.bddl')),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        for g in (sys.argv[1:] or ['Q18e','G18e','H18e']):
            for f in sorted((R/g).glob('*/run.json')):inspect(env,f)
    finally:env.close()
