"""Independent compact A56 reader. No model, controller or inferred supervision."""
from pathlib import Path
import hashlib,json,sys
from collections import Counter
import numpy as np


def review(root,manifest="A56.tsv"):
    verified=0;missing=0
    for line in (root/manifest).read_text().splitlines():
        digest,size,name=line.split('\t');p=root/name
        if not p.is_file():missing+=1;continue
        b=p.read_bytes();assert len(b)==int(size) and hashlib.sha256(b).hexdigest()==digest
        verified+=1
    output=[]
    for p in sorted((root/'runs').iterdir()):
        events=json.loads((p/'events.json').read_bytes());calls={};tokens=Counter();requests=0
        for f in sorted(p.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0])):
            r=json.loads(f.with_name(f.name.replace('request','response')).read_bytes());requests+=1
            tokens.update(r.get('usage',{}))
            for c in r.get('choices',[{}])[0].get('message',{}).get('tool_calls') or []:
                assert c['id'] not in calls
                calls[c['id']]=(c['function']['name'],json.loads(c['function']['arguments']))
        tools=[];captures=[];missing_body=[]
        for c in events['calls']:
            n,args=calls[c['id']];assert c['tool']==n
            tools.append(n)
            if n=='get_robot_snapshot' and c['result'].get('snapshot_id'):
                sid=c['result']['snapshot_id'];file=p/(sid+'.body.json')
                if file.exists():
                    body=json.loads(file.read_bytes())['measurement']
                    captures.append(body['time_s'])
                else:missing_body.append(sid)
        with np.load(p/'physics.npz',allow_pickle=False) as z:
            assert all(np.isfinite(z[k]).all() for k in z.files)
            samples=len(z['time']);end=float(z['time'][-1])
        output.append(dict(run=p.name,requests=requests,tokens=dict(tokens),tools=dict(Counter(tools)),
                           captures_s=captures,missing_body_snapshots=missing_body,trajectory_samples=samples,trajectory_last_s=end,
                           declared_physical=json.loads((p/'layers.json').read_bytes())['physical'],
                           scope='Declared strict score not independently recomputed without the full solve/contact archive.'))
    return dict(verified=verified,missing=missing,runs=output)

if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'A56.tsv'),indent=2))
