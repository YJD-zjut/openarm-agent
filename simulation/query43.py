"""Post-hoc text swap only. Re-run archived image and box, paired identical CV RNG."""
from inspect43 import *
from viewpoint10 import MetricView
import cv2
for v in rows(out/'release/plans.jsonl'):
    d=Path('runs')/v['run'];cam=v['camera']
    s=dict(np.load(d/'1.npz'));k=s[cam+'_K']
    view=MetricView(s[cam],s[cam+'_z'],s[cam+'_T'],dict(fx=k[0,0],fy=k[1,1],ppx=k[0,2]+.5,ppy=k[1,2]+.5),'audit',cam,'libero','world')
    def locate(text):
        cv2.setRNGSeed(0)
        r,m=view.locate(text,v['box'])
        return hashlib.sha256(m.tobytes()).hexdigest()
    first=locate(v['query']);second=locate('ketchup' if v['key'][0]=='B' else 'barbecue sauce')
    print(json.dumps(dict(key=v['key'],mode=v['mode'],orig=v['query'],same=first==second,reproduced=first==v['mask'],first=first,second=second)))
