"""Compare actual input images for different hidden interventions without inspecting model internals."""
from pathlib import Path
from PIL import Image
import sys,json,base64,io,os
import numpy as np
j=Path(os.environ['R04_OUTPUT']).parent
def get(t):
    report=json.loads((j/f'R04M-RB34{t}/{t}.json').read_bytes())
    p=Path(sys.argv[1])/report['summary']['run']
    assert not report['summary']['recorded']
    print(t,report['summary']['capture_times'],report['physical']['physical']['target']['zone_error_m'])
    for i in range(report['summary']['requests']):
        w=json.loads((p/f'{i}.request.json').read_bytes())
        yield [np.array(Image.open(io.BytesIO(base64.b64decode(z['image_url']['url'].split(',')[1])))) for m in w['messages']
            if isinstance(m['content'],list) for z in m['content'] if z['type']=='image_url']
for i,(a,b) in enumerate(zip(get('A'),get('C'),strict=True)):
    diffs=[]
    for u,v in zip(a,b,strict=True):
        dif=np.abs(u.astype(int)-v)
        diffs.append([int(dif.max()),round(float(dif.mean()),5),int(np.any(dif,axis=-1).sum())])
    print(i,diffs)
