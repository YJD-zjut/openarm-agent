"""Independent A17 frozen-history audit. CPU only, never invoke the model."""
import base64, hashlib, io, json, os, runpy
from pathlib import Path
import numpy as np
from PIL import Image
from rua_r05m.window_review_check import restore
from rua_r04b.review import fetch

home=Path.home()
root=home/'evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4'
ref=home/'evorua-sim-runtime/R05M-sources/c9dfe5d7'
res=ref/'rua_r05/results/B02'
sha=lambda b:hashlib.sha256(b).hexdigest()
digest=lambda x:sha(json.dumps(x,ensure_ascii=False).encode())
project=runpy.run_path(str(ref/'rua_r05/snapshot_context.py'))['project']
table=json.loads((res/'replay.json').read_bytes())
assert len(table)==43
ids=[]
changed=[]
for i,r in enumerate(table):
    raw=json.loads((root/f'{i}.request.json').read_bytes())
    assert digest(raw)==r['raw'] and i==r['i']
    new=dict(raw,messages=project(raw['messages']))
    assert digest(raw)==r['raw'] and digest(new)==r['projected'],i
    assert [sum(part['type']=='image_url' for m in x['messages'] if isinstance(m.get('content'),list)
                for part in m['content']) for x in (raw,new)]==r['images']
    if i<42:
        reply=json.loads((root/f'{i}.response.json').read_bytes())
        assert reply['prompt_tokens']==r['original_tokens']
    if new!=raw:changed.append(i)
    if i>=16:
        assert new['messages'][-3:]==raw['messages'][-3:]
        b=json.loads(raw['messages'][-2]['content'])
        sid=b['snapshot_id']
        assert sid==r['latest'] and b['operation_number']==3
        ids.append(sid)
        for k,cam in [(0,'d415'),(2,'d435')]:
            data=raw['messages'][-1]['content']
            assert data[k]['text']==cam
            assert base64.b64decode(data[k+1]['image_url']['url'].split(',')[1])==(root/(sid+cam+'.png')).read_bytes()
assert len(set(ids))==27 and new==json.loads((res/'request.json').read_bytes())
resp=json.loads((res/'response.json').read_bytes())
assert resp['message']['tool_calls'][0]['function']['name']=='get_robot_snapshot'
print('43 hashes each, 54 PNG, changed',changed,flush=True)
sim=restore(root)
if isinstance(sim,tuple):sim=sim[0]
def state():
    return sim.snap,len(sim.ops),set(sim.cameras_by_id)
before=state()
evidence=[]
for sid in ids:
    for cam in ('d415','d435'):
        info=fetch(sim,sid,cam)
        parts=info.pop('_images')
        assert info['snapshot_id']==sid and not info['executed'] and not info['action_snapshot']
        url=next(x['image_url']['url'] for x in parts if x['type']=='image_url')
        rgb=np.array(Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))))
        assert np.array_equal(rgb,np.array(Image.open(root/(sid+cam+'.png'))))
        assert state()==before
        evidence.append([sid,cam,sha(rgb.tobytes())])
try:fetch(sim,'absent','d415')
except (KeyError,ValueError):pass
else:raise AssertionError('missing id accepted')
for key in ['backend.py','transport08.py','rua_r05m/placement_preview.py']:
    assert (ref/key).read_bytes()==Path(key).read_bytes()
bad=raw['messages'][-9:]
from copy import deepcopy
negative=[]
for control in ('execution_unknown','operation_number','error'):
    trial=deepcopy(bad)
    row=json.loads(trial[4]['content'])
    row[control]=True
    trial[4]['content']=json.dumps(row)
    assert project(trial)==trial
    negative.append(control)
audit=dict(changed=changed,matched=43,pixels=evidence,negative=negative,source_sha=sha((ref/'rua_r05/snapshot_context.py').read_bytes()),B183=resp['message']['tool_calls'])
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(audit,indent=2))
print('54 readbacks and three controls OK')
