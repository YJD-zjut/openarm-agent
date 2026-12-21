"""B-M01. Extract only the recorded sample arrays; verify file and array identities."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from r03f_evidence import events,root
from r01_session import CAMS
def digest(raw):return hashlib.sha256(raw).hexdigest()

def check(tag,origin=None):
    d=Path('r04b_checks')/tag
    if origin is not None:d.mkdir(exist_ok=False)
    job=json.loads((root/(tag+'-job.json')).read_bytes())
    files=json.loads((root/tag/'files.json').read_bytes())
    index=[]
    for e in events(tag):
        if e['kind']!='sample':continue
        key=str(e['source_index'])+'.npz'
        out=d/key
        keys=[c+s for c in CAMS for s in ('_z','_K','_T')]
        if origin is not None:
            f=origin/job['ledger']['run']/key
            assert digest(f.read_bytes())==files[key]
            with np.load(f,allow_pickle=False) as data:np.savez_compressed(out,**{k:data[k] for k in keys})
        with np.load(out,allow_pickle=False) as a:
            assert set(a.files)==set(keys)
            shapes={}
            for k in keys:
                arr=a[k]
                assert digest(arr.tobytes())==e['hashes'][k]
                shapes[k]=[str(arr.dtype),list(arr.shape)]
            index.append(dict(snapshot=e['snapshot_id'],step=e['state']['steps'],source=key,source_sha256=files[key],
                         extracted_sha256=digest(out.read_bytes()),fields=shapes))
    path=d/'index.json'
    if origin is not None:path.write_text(json.dumps(index,indent=1))
    assert index==json.loads(path.read_text())
    print(tag,len(index))
    return len(index)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    origin=Path(sys.argv[1]) if len(sys.argv)==2 else None
    assert sum(check(t,origin) for t in ('R04S151','R04S152'))==25
