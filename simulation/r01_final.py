"""Replay only to original D043-B boundary. No continuation permission."""
import hashlib, json, subprocess, sys, shutil
from pathlib import Path as P
import numpy as np
def digest(b):return hashlib.sha256(b).hexdigest()
def check(k):
    base=P('../../b43')/k
    d=P('../../R01/gates')/k
    d.mkdir()
    log=json.loads((base/'branch.json').read_text())
    cfg=json.loads((base/'config.json').read_text())
    src=(base/'panda11.py').read_text()
    assert src==subprocess.check_output(['git','show',log['worker']+':simulation/panda11.py'],text=True)
    cur=P('panda11.py').read_text()
    patch=cur[cur.index('                            # R01-05'):cur.index('            except ValueError')].rstrip()
    old='                            error = "endpoint_residual"'
    assert src.count(old)==1
    new=src.replace(old,patch)
    if k not in ('A17','C17'):assert new==cur
    (d/'panda11.py').write_text(new)
    for f in ('suite12.py','limits13.py','servo13.py','config.json'):
        if (base/f).exists():shutil.copyfile(base/f,d/f)
    st=P('../../../v12')/(k[0]+'.npy') if k in ('A17','C17') else P('runs/cross14')/str(cfg['fixture14'])/'states.npy'
    proc=subprocess.Popen([sys.executable,'-B',str(d/'panda11.py'),str(d),str(st),str(cfg['initial'])],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    receipts=[]
    try:
        for i,r in enumerate(log['receipts']):
            print(json.dumps(log['seq'][i]),file=proc.stdin,flush=True)
            for line in proc.stdout:
                if line.strip()=='READY '+str(i):break
            else:raise RuntimeError(k)
            with np.load(d/f'{i}.npz') as a,np.load(base/f'{i}.npz') as b:
                for field in ('steps','eef','quat','jaw','history','time'):
                    assert np.array_equal(a[field],b[field]),(k,field)
                before,after=str(b['error']),str(a['error'])
                assert before==r['error']
                receipts.append([i,int(a['steps']),before,after])
                if before or after:break
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=30)==0
    t=(d/'evaluation/trace.jsonl').read_bytes()
    assert t==b''.join((base/'evaluation/trace.jsonl').read_bytes().splitlines(True)[:len(t.splitlines())])
    assert len(t.splitlines())==log['matched']
    assert (before!=after)==(k in ('A17','C17','U3')) and (not after or after=='endpoint_residual')
    return dict(key=k,worker=log['worker'],patched=digest(new.encode()),receipts=receipts,steps=len(t.splitlines()),trace=digest(t))
with P('../../R01/gates/release/endpoint.jsonl').open('x') as f:
    for k in ('K41','K42','K44','B42','B44','U3','A17','C17'):
        print(json.dumps(check(k)),file=f,flush=True)
