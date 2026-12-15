"""D043-C. Isolated simulator only. Historical low-level prefix and frozen last operation."""
from pathlib import Path as P
import numpy as np,json,sys,hashlib,subprocess as sp,time,traceback,os
from scipy.spatial.transform import Rotation as R
from limits13 import preflight
def read(p):return json.loads(p.read_text())
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def run(r,out):
    src=P('../../..')/r['refs'][0].split('runs/')[0]/'runs'/r['run']
    cfg=read(src/'config.json')
    st=src.parent/'cross14'/str(cfg['fixture14'])/'states.npy' if 'fixture14' in cfg else P('../../../v12')/(cfg['suite12']+'.npy')
    calls=read(src/'events.json')['calls']
    last=next(c for c in calls if c['result'].get('reason')=='step_budget')
    tr=src/'evaluation/trace.jsonl'
    assert hashlib.sha256(tr.read_bytes()).hexdigest()==r['trace_sha']
    t=rows(tr)
    a=r['start'];assert a==last['result']['before']['steps'] and len(t)==230
    if 'preview_id' in last.get('args',{}):pid=last['args']['preview_id']
    elif (src/(src.name+'.jsonl')).exists():
        decisions=rows(src/(src.name+'.jsonl'))
        pid=[v['intent']['args']['preview_id'] for v in decisions if v['kind']=='decision' and v['intent'].get('tool')=='execute_grasp_attempt'][-1]
    else:
        pid=[json.loads(c['function']['arguments'])['preview_id'] for v in read(src/'history.json') for c in v.get('tool_calls',[]) if c['function']['name']=='execute_grasp_attempt'][-1]
    opt=next(z for c in calls for z in c['result'].get('preview',c['result']).get('options',[]) if z['preview_id']==pid)
    q=R.from_euler('ZX',[opt['yaw_rad'],np.pi]).as_quat().tolist()
    def go(x):return dict(xyz=list(x),quat=q)
    place=r['phase']!='grasp'
    if place:
        route=rows(src/'route.jsonl')[-1]
        above=np.array(route['end']);x=above.copy();x[2]=[v['result']['high_m'] for v in calls if 'high_m' in v['result']][-1]+.037
        assert len(route['via'])==2 and abs(x[2]-[c['result']['high_m'] for c in calls if 'high_m' in c['result']][-1]-.037)<1e-9
        seq=[go(v) for v in route['via']]+[go(above),go(x),dict(grip=-1),go(above)]
    else:
        x=np.array(opt['contact_m']);above=x+[0,0,.085]
        seq=[dict(grip=-1),go(above),go(x),dict(grip=1),go(above)]
    assert t[a-1]['u'][-1]==(1 if place else -1)
    base=P('panda11.py').read_text();worker=P('long38.py').read_text()
    assert worker.replace('280','230')==base
    if 'evidence13/' in r['refs'][0]:
        def historical(name):return sp.check_output(['git','show','5fd7789:simulation/'+name])
        for name in ('servo13.py','limits13.py','suite12.py'):(out/name).write_bytes(historical(name))
        base=historical('panda11.py').decode()
        assert base.count('230')==2
        worker=base.replace('230','280')
    site='        for i, line in enumerate(sys.stdin):'
    assert worker.count(site)==1
    worker=worker.replace(site,'''        for u in json.loads((out/'prefix.json').read_text()):
            g=float(u[-1])
            step(np.array(u))
'''+site)
    (out/'worker.py').write_text(worker)
    (out/'prefix.json').write_text(json.dumps([v['u'] for v in t[10:a]]))
    (out/'config.json').write_text(json.dumps(cfg))
    rec=dict(**r,preview=pid,seq=seq,receipts=[],matched=0,completed=False)
    proc=sp.Popen([sys.executable,'-B',str(out/'worker.py'),str(out),str(st),str(cfg['initial'])],stdin=sp.PIPE,stdout=sp.PIPE,text=True,env=dict(os.environ,PYTHONPATH=str(P.cwd())+':'+os.getenv('PYTHONPATH','')))
    try:
        for i,c in enumerate(__import__('itertools').chain([None],seq)):
            proc.stdin.write(json.dumps(c)+'\n');proc.stdin.flush()
            while True:
                l=proc.stdout.readline()
                if not l:raise RuntimeError('worker exit')
                if l.strip()=='READY '+str(i):break
            with np.load(out/f'{i}.npz') as z:
                err=str(z['error']);gap=float(np.ptp(z['jaw']))
                n=int(z['steps'])
                rec['receipts'].append(dict(i=i,n=n,err=err,gap=gap,xyz=z['eef'].tolist()))
                cur=rows(out/'evaluation/trace.jsonl')
                assert len(cur)==n
                if cur[:230]!=t[:n]:
                    rec['mismatch']=next(j for j,(u,v) in enumerate(zip(cur,t),1) if u!=v)
                    break
                rec['matched']=min(230,n)
                if err:break
                via_regrasp='e2/v19e/' in r['refs'][0] and not place
                if via_regrasp and i==1:
                    mid=(z['eef']+above)/2
                    mid[2]=max(z['eef'][2],above[2])
                    if np.linalg.norm(above-z['eef'])>.5:
                        seq.insert(1,go(mid))
                    preflight(z['eef'],[v['xyz'] for v in seq[1:] if 'xyz' in v],float(z['base_z']),float(z['surface']))
                if (i==0 and not via_regrasp) or (place and i==2):
                    preflight(z['eef'],[v['xyz'] for v in seq[i:] if 'xyz' in v],float(z['base_z']),float(z['surface']))
                if place and i<=3 and gap<.003 or not place and i==len(seq) and gap<=.003:
                    rec['load_fail']=True;break
        else:rec['completed']=True
    finally:
        proc.stdin.close();rec['exit']=proc.wait(timeout=30)
        (out/'branch.json').write_text(json.dumps(rec))
    return rec
if __name__=='__main__':
 for r in rows(P('../../audit43/release/budget.jsonl')):
    out=P(sys.argv[1])/r['run'][:8]
    if len(sys.argv)>2 and not any(out.name.startswith(s) for s in sys.argv[2:]):continue
    out.mkdir();start=time.monotonic()
    try:
        z=run(r,out)
        print(out.name,z['matched'],z.get('mismatch'),z['completed'],z['receipts'][-1]['n'],z['receipts'][-1]['err'],round(time.monotonic()-start,2),flush=True)
    except Exception as e:
        print(out.name,repr(e),flush=True);traceback.print_exc()
