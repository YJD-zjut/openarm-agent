"""Reconstruct native ROI and locate its bytes on accepted subsequent model wires."""
from r03f_evidence import root,events
from r02_detail import metric,crop
import base64,hashlib,io,json,sys
from pathlib import Path
import numpy as np
from PIL import Image

def audit(path):
    run=Path(path.read_text().splitlines()[0])
    d=root/path.name
    hashes=json.loads((d/'files.json').read_bytes())
    log=events(path.name)
    accepted={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    decisions={v['intent']['call_id']:v['intent']['args'] for v in log if v['kind']=='decision' and v['intent']['name']=='detail'}
    result=[]
    for i,e in enumerate(log):
        if e['kind']!='receipt' or 'origin_native' not in e['result']:continue
        r=e['result']
        a=decisions[e['call_id']]
        u,v=crop(a['camera'],a['x'],a['y'])
        assert [u,v]==r['origin_native'] and r['source_snapshot']==a['snapshot_id']
        name=str(r['packet'])+'.npz'
        assert hashlib.sha256((run/name).read_bytes()).hexdigest()==hashes[name]
        with np.load(run/name) as data:
            assert float(data['time'])==r['sim_s'] and str(data['camera'])==a['camera']
            assert metric(data,[u,v],192,192)==r['center_surface']
            tile=data['rgb'][v:v+384,u:u+384]
            found=[]
            for q in log[i+1:]:
                if q['kind']!='preflight' or q['wire'] not in accepted:continue
                raw=(run/(str(q['turn'])+'.wire')).read_bytes()
                assert hashlib.sha256(raw).hexdigest()==q['wire']
                for m in json.loads(raw)['messages']:
                    if not isinstance(m['content'],list):continue
                    for t in m['content']:
                        if t['type']!='image_url':continue
                        png=base64.b64decode(t['image_url']['url'].split(',')[1])
                        if np.array_equal(np.asarray(Image.open(io.BytesIO(png))),tile):
                            found.append(dict(turn=q['turn'],bound=e['call_id'] in str(m),png=hashlib.sha256(png).hexdigest()))
                if found:break
        result.append(dict(call=e['call_id'],packet=name,camera=a['camera'],center=r['center_surface'],delivery=found))
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    for a in map(Path,sys.argv[1:]):
        v=audit(a)
        (root/(a.name+'-roi.json')).write_text(json.dumps(v,indent=2))
        print(a.name,len(v),[r['delivery'][0]['turn'] if r['delivery'] else None for r in v])
