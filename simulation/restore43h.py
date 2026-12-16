"""Offline history only. Reconstruct every archived D041 state without advancing."""
from oracle13 import *
from pathlib import Path as P
import hashlib
root=P('../../h43/release')
for line in (l[5:] for l in open('../../d41/paired.log') if l.startswith('MROW ')):
 z=json.loads(line);p=P('runs')/z['run'];k=z['key']
 f=p/'evaluation/trace.jsonl'
 assert hashlib.sha256(f.read_bytes()).hexdigest()==z['trace_sha']
 scene=P('runs/cross14')/str(json.loads((p/'config.json').read_text())['fixture14'])/'task.bddl'
 name=('ketchup' if k[0]=='K' else 'bbq_sauce')+'_1'
 assert name in scene.read_text().split('(:goal')[-1]
 env=OffScreenRenderEnv(bddl_file_name=str(scene.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
    env.seed(101);env.reset();e=env.env;s=e.sim;m=s.model
    out=[]
    for j,l in enumerate(open(f),1):
        t=json.loads(l);assert t['step']==j
        s.set_state_from_flattened(np.array(t['state']));s.forward()
        pos={n:s.data.body_xpos[i].copy() for n,i in e.obj_body_id.items()}
        if j==10:start=pos
        contact=set()
        for c in s.data.contact[:s.data.ncon]:
            a,b=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in [c.geom1,c.geom2]]
            for u,v in [(a,b),(b,a)]:
                if u.startswith(name+'_'):contact.add(v)
        out.append(dict(i=j,pred=bool(env.check_success()),saved=t['success'],other=sorted(contact),xyz=np.r_[pos[name],pos['basket_1']].tolist(),lift=float(1000*(pos[name]-start[name])[2]) if j>=10 else None,up=max(float((pos[n]-start[n])[2]*1000) for n in pos if n!=name) if j>=10 else None))
    (root/(k+'.json')).write_text(json.dumps(out))
    print(k,len(out),sum(x['pred']!=x['saved'] for x in out),flush=True)
 finally:env.close()
