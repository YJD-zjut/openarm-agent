"""Offline only. Reconstruct named target movement without exposing labels to actors."""
from oracle13 import *
import sys
targets=dict(A='akita_black_bowl_1',B='akita_black_bowl_1',C='alphabet_soup_1',D='butter_1')
def audit(key,p,env):
    folder=p.parents[2]/json.loads(p.read_text())['run']
    ev=json.loads((folder/'events.json').read_text())
    trace=[json.loads(x) for x in (folder/'evaluation/trace.jsonl').read_text().splitlines()]
    res=report(env,folder)
    assert res['logged']==res['official']
    def poses(step):
        assert trace[step-1]['step']==step
        env.set_init_state(np.array(trace[step-1]['state']))
        return {k:env.sim.data.body_xpos[v].copy() for k,v in env.env.obj_body_id.items()}
    initial=poses(10)
    target=targets[key[0]]
    actions=[]
    for c in ev['calls']:
        r=c['result']
        if 'after' not in r or 'steps' not in r['after']:continue
        step=r['after']['steps']
        end=poses(step)
        dz={n:round(float(1000*(v[2]-initial[n][2])),2) for n,v in end.items()}
        actions.append(dict(tool=c['tool'],status=r['status'],reason=r.get('reason'),step=step,dz=dz[target],raised=[k for k,v in dz.items() if v>50],gap_mm=round(1000*r['after']['opening_m'],2)))
    hist=json.loads((folder/'history.json').read_text())
    text=hist[-1].get('content') if hist[-1]['role']=='assistant' else None
    print(key,res['official'],[(r['status'],r['dz'],r['gap_mm'],r['raised']) for r in actions],flush=True)
    return dict(key=key,actions=actions,final=text,termination=ev['termination'],steps=len(trace)-10,ever=any(r['success'] for r in trace[10:]),**res)
def main():
    group=sys.argv[1]
    root=Path('runs')
    with (root/(group+'.audit.jsonl')).open('x') as f:
        for k,t in TASKS.items():
            paths=([next(root.glob('*13/'+k+str(j)+'/run.json')) for j in [8,17,26,35,44]] if group=='historic17b' else sorted((root/group).glob(k+'*/run.json')))
            if not paths:continue
            env=OffScreenRenderEnv(bddl_file_name=str(Path(get_libero_path('bddl_files'))/(t+'.bddl')),camera_heights=384,camera_widths=384,camera_depths=True)
            try:
                env.seed(101)
                env.reset()
                for p in paths:print(json.dumps(audit(p.parent.name,p,env)),file=f,flush=True)
            finally:env.close()
if __name__=='__main__':main()
