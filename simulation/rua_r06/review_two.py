"""Independent physical windows from Monitor's TWO4 portable source files."""
import json,subprocess,tarfile,io,hashlib,sys
from pathlib import Path
import numpy as np
from rua_r06.reconcile import check


def audit(repo,rev):
    prefix='research/r06_monitor/I03-TWO/'
    def read(n):return subprocess.check_output(['git','show',rev+':'+prefix+n],cwd=repo)
    manifest={p:(h,int(n)) for h,n,p in (r.split('\t') for r in read('TWO4.tsv').decode().splitlines())}
    files={}
    with tarfile.open(fileobj=io.BytesIO(read('TWO4.physical.tar.xz'))) as t:
        for m in t:
            check(m.isfile() and '..' not in Path(m.name).parts,'member')
            n=Path(m.name).name;check(n not in files and n in manifest,'identity')
            b=t.extractfile(m).read();h,size=manifest[n]
            check(len(b)==size and hashlib.sha256(b).hexdigest()==h,'digest');files[n]=b
    ops=json.loads(files['operations.json']);contacts=json.loads(files['contacts.json']);layout=json.loads(files['layout.json'])
    with np.load(io.BytesIO(files['physics.npz']),allow_pickle=False) as z:t=z['time'].reshape(-1);q=z['qpos']
    check(len(t)==len(q)==len(contacts) and bool(np.all(np.diff(t)>0)),'time')
    check(len(ops)==4 and len({o['attempt_id'] for o in ops})==4,'operations')
    check(all(o['status']=='completed' and not o['halted'] for o in ops),'status')
    pads={f'openarm_right_{s}_finger_collision' for s in ('left','right')}
    windows=[]
    for j in range(2):
        a,b=ops[2*j:2*j+2];lo=a['actual_before']['sim_time'];hi=b['actual_after']['sim_time']
        check(a['actual_after']['sim_time']==b['actual_before']['sim_time'],'continuity')
        if j:check(lo==ops[2*j-1]['actual_after']['sim_time'],'world continuity')
        ids=np.where((t>=lo-1e-9)&(t<=hi+1e-9))[0];objects={}
        for name,k in layout.items():
            xyz=q[ids,k:k+3];rest=[];held=[]
            for i in ids:
                peers={p for pair in contacts[i] if name in pair for p in pair if p!=name}
                rest.append('front_table' in peers and not peers.intersection(pads))
                held.append('front_table' not in peers and len(peers.intersection(pads))==2)
            def longest(mask):
                start=None;spans=[]
                for n,v in enumerate(mask):
                    if v and start is None:start=n
                    if start is not None and (not v or n==len(mask)-1):
                        end=n if v else n-1;spans.append(float(t[ids[end]]-t[ids[start]]));start=None
                return max(spans,default=0)
            objects[name]=dict(samples=len(ids),rise_m=float((xyz[:,2]-xyz[0,2]).max()),xy_m=float(np.linalg.norm((xyz[-1]-xyz[0])[:2])),max_drift_m=float(np.linalg.norm(xyz-xyz[0],axis=1).max()),table_no_finger_samples=sum(rest),longest_table_no_finger_s=longest(rest),longest_opposed_off_table_s=longest(held))
        windows.append(dict(start_s=lo,end_s=hi,objects=objects))
    return dict(revision=rev,verified_members=len(files),missing=len(manifest)-len(files),windows=windows,
        scope='Independent source hash, operation continuity and sampled physical windows. Developer-selected layout/actions, not autonomous behavior or generalizable safety. No training qualification.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),sys.argv[2]),indent=2))
