"""D043-B local simulator replay, never talks to a real robot or model.
Original workers isolated in output. Authorization confined to the already issued operation.
"""
from pathlib import Path as P
import sys,json,subprocess as sp,hashlib,time,shutil,os
import numpy as np
from scipy.spatial.transform import Rotation as R
def read(p):return json.loads(p.read_text())
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def git(arg):return sp.check_output(['git','show',arg])
def test(key,out):
    old=key in ['A17','C17']
    rev={'A17':'ef2dcd4','C17':'61bfd4c'}.get(key,'e6858f2')
    rev=sp.check_output(['git','rev-parse',rev],text=True).strip()
    sub=out/key;sub.mkdir()
    sim=P('../../../prod/simulation') if old else P('.')
    f={'A17':'frozen12','C17':'engine13','U3':'TG18f'}.get(key,'YA18f')
    d=sim/'runs'/read(sim/'runs'/f/key/'run.json')['run']
    cfg=read(d/'config.json')
    if old:
        st=P('../../../v12')/(key[0]+'.npy')
        assert hashlib.sha256(st.read_bytes()).hexdigest()==read(sim/'runs'/f/'freeze.json')['manifest'][key[0]]['sha']
    else:st=P('runs/cross14')/str(cfg['fixture14'])/'states.npy'
    for name in ['panda11.py','suite12.py']+([] if key=='A17' else ['limits13.py'])+([] if old else ['servo13.py']):
        (sub/name).write_bytes(git(rev+':simulation/'+name))
    (sub/'config.json').write_text(json.dumps(cfg))
    src=rows(d/'evaluation/trace.jsonl')
    rc=[v['result'] for v in read(d/'events.json')['calls']]
    if old:
        args={c['function']['name']:json.loads(c['function']['arguments']) for v in read(d/'history.json') for c in v.get('tool_calls',[])}
        pid=args['execute_grasp_attempt']['preview_id']
    else:pid=next(v['args']['preview_id'] for v in rows(d/(d.name+'.jsonl')) if v['kind']=='proposal' and v['tool']=='execute_grasp_attempt')
    o=next(o for c in rc for o in c.get('preview',c).get('options',[]) if o['preview_id']==pid)
    x=np.array(o['contact_m']);q=R.from_euler('ZX',[o['yaw_rad'],np.pi]).as_quat()
    up=x+[0,0,.085]
    def go(v):return dict(xyz=v.tolist(),quat=q.tolist())
    seq=[None,None,dict(grip=-1),go(up),go(x),dict(grip=1),go(up)]
    if key=='C17':
        loc={z['id']:z for z in rc if 'center_xy_m' in z}
        dest=loc[args['place_on_support']['target_id']]
        origin=loc[args['prepare_grasp_preview']['object_id']]
        delta=x[:2]-origin['center_xy_m']
        target=np.r_[dest['center_xy_m']+delta,dest['high_m']+.037]
        above=target+[0,0,.065]
        seq.extend([None,go(above),go(target),dict(grip=-1),go(above)])
    log=dict(key=key,worker=rev,source=d.name,source_steps=len(src),preview=pid,seq=seq,receipts=[],amended=False)
    path=sub/'evaluation/trace.jsonl'
    t=time.monotonic()
    proc=sp.Popen([sys.executable,'-B',str(sub/'panda11.py'),str(sub),str(st),str(cfg['initial'])],stdin=sp.PIPE,stdout=sp.PIPE,text=True)
    try:
        for i,c in enumerate(seq):
            proc.stdin.write(json.dumps(c)+'\n');proc.stdin.flush()
            while True:
                line=proc.stdout.readline()
                if not line:raise RuntimeError('worker ended')
                if line.strip()=='READY '+str(i):break
            with np.load(sub/f'{i}.npz') as z:
                n=int(z['steps']);err=str(z['error']);gap=float(np.ptp(z['jaw']))
                result=dict(i=i,n=n,error=err,gap=gap)
                if c and 'xyz' in c:
                    mm=float(1000*np.linalg.norm(c['xyz']-z['eef']))
                    rad=float((R.from_quat(c['quat'])*R.from_quat(z['quat']).inv()).magnitude())
                    result.update(mm=mm,rad=rad)
                log['receipts'].append(result)
                if not log['amended']:
                    tt=rows(path)
                    assert len(tt)==n
                    if tt!=src[:n]:
                        log['first_difference']=next((j+1 for j,(a,b) in enumerate(zip(tt,src)) if a!=b),n)
                        break
                    log['matched']=n
                if err:
                    if err!='endpoint_residual' or len(z['history'])!=54 or mm>=3 or rad>=.045:break
                    assert not log['amended'] and n==len(src)
                    log['amended']=True
                if i in (6,8) and gap<=.003:break
        log['finished']=len(log['receipts'])==len(seq) and not err and 'first_difference' not in log and (key=='C17' or gap>.003)
    finally:
        proc.stdin.close()
        log['exit']=proc.wait(timeout=30);log['seconds']=time.monotonic()-t
        (sub/'branch.json').write_text(json.dumps(log))
        print(key,log.get('matched'),log.get('first_difference'),log['amended'],log.get('finished'),log['receipts'][-1:] ,flush=True)
    assert log['exit']==0
if __name__=='__main__':
 for k in sys.argv[1:]:test(k,P('../../b43'))
