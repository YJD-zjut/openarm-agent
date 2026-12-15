"""RGB pixel statistics and mean valid-window Gaussian SSIM per channel."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def smooth(x):
    return gaussian_filter(x,(1.5,1.5,0),truncate=3.333333333)[5:-5,5:-5]


def score(a,b):
    assert a.shape==b.shape and a.ndim==3 and a.shape[-1]==3
    d = abs(a-b)
    y,x = np.where(d.max(2)>0)
    if not len(x):
        return dict(changed=0,ssim=1.,mae=0.,rmse=0.,peak=0,bbox=None)
    u,v = smooth(a),smooth(b)
    c,k = 2.55**2,7.65**2
    s = (2*u*v+c)*(2*(smooth(a*b)-u*v)+k)/((u*u+v*v+c)*(smooth(a*a)+smooth(b*b)-u*u-v*v+k))
    return dict(changed=len(x),mae=float(d.mean()),rmse=float(np.sqrt((d*d).mean())),
                ssim=float(s.mean()),peak=int(d.max()),bbox=list(map(int,[x.min(),y.min(),x.max(),y.max()])))


if __name__=="__main__":
    root=Path(__file__).parent
    results={}
    for line in (root/"desktop-images.sha256").read_text().splitlines():
        digest,name=line.split()
        p=Path(sys.argv[1])/name
        if not name.endswith(".png") or not p.exists():
            continue
        ref=root/"desktop"/name
        assert hashlib.sha256(ref.read_bytes()).hexdigest()==digest
        a,b=[np.asarray(Image.open(f).convert("RGB"),dtype=float) for f in (ref,p)]
        r=score(a,b)
        r["file_matches"]=hashlib.sha256(p.read_bytes()).hexdigest()==digest
        if r["changed"]:
            Image.fromarray(np.minimum(abs(a-b)*16,255).astype("uint8")).save(Path(sys.argv[2])/("diff-"+name))
        results[name]=r
    assert len(results) in (4,14,16)
    print(json.dumps(results,indent=2))
