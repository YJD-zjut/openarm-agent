"""Read-only comparison of stored fixture states; not task or safety evaluation."""
import hashlib,json
from pathlib import Path
import numpy as np
root=Path('runs/cross14');baseline=np.load(root/'3302/states.npy',allow_pickle=False)
out={}
for p in sorted(root.glob('*/states.npy')):
 a=np.load(p,allow_pickle=False)
 out[p.parent.name]=dict(shape=list(a.shape),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),identical_to_3302=bool(np.array_equal(a,baseline)),different_coordinates=int(np.count_nonzero(a!=baseline)) if a.shape==baseline.shape else None)
print(json.dumps(out,indent=2))
