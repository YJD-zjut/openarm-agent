"""Developer readback on every PROF3 observation. Evaluator coordinates stay offline."""
from pathlib import Path
from hashlib import sha256
import json, os, io
import numpy as np
from rua_perception.observation import Identity, Observation
from .probability_regions import ProbabilityRegions
from .visible_change import compare

out=Path(os.environ['R04_OUTPUT'])
root=out.parent/'M05-R06PROF3'
data=json.loads((root/'result.json').read_bytes())
run=data['run']
from .openarm_feed import OpenArmFeed
from .probability_regions import binding
import platform, sys, scipy
np.show_config()
if hasattr(np,'show_runtime'):
    np.show_runtime()
print(platform.machine(), sys.version, scipy.__version__, flush=True)
feed=OpenArmFeed(Path('runs')/run,data['rows'][0]['source']['reference'],['d415','d435'],lambda *args,**kwargs:None)
feed.poll()
feed.finish_publications()
views={}
for r in data['rows']:
    def read(key,digest):
        raw=(root/r[key]).read_bytes()
        assert sha256(raw).hexdigest()==r[digest]
        return np.load(io.BytesIO(raw),allow_pickle=False)
    with read('input_file','input_sha256') as z,read('file','output_sha256') as o:
        obs=Observation(Identity(**json.loads(str(z['identity']))),z['rgb'],z['z'],z['K'],z['T'],json.loads(str(z['body'])))
        original=feed.observation(r['source'],r['camera'])
        assert binding(original)==binding(obs)
        assert r['source']['run']==run
        reg=ProbabilityRegions(obs,o['probability'],r['description'],r['result']['backend'])
        assert reg.page()==r['result'] and np.array_equal(reg.labels,o['labels'])
        views.setdefault(r['camera'],[]).append(reg)
records=[]
for camera,frames in views.items():
    frames.sort(key=lambda x:x.obs.identity.time_s)
    for a,b in zip(frames,frames[1:]):
        pairs=[compare(a,x['region_id'],b,y['region_id'],first_run=run,second_run=run)
               for x in a.page()['regions'] for y in b.page()['regions']]
        records.append(dict(camera=camera,t=[a.obs.identity.time_s,b.obs.identity.time_s],pairs=pairs))
a,b=views['d415'][:2]
x,y=[v.page()['regions'][0]['region_id'] for v in (a,b)]
for args,second in [((a,x,b,y),'foreign'),((b,y,a,x),run),((a,y,b,x),run),((a,x,a,x),run)]:
    try:compare(*args,first_run=run,second_run=second)
    except ValueError:continue
    raise AssertionError('invalid pair accepted')
(out/'visible.json').write_text(json.dumps(records,allow_nan=False))
# Only after freezing the visual comparisons, align physical ground truth.
source=Path('runs')/run
address=json.loads((source/'layout.json').read_bytes())['block0']
with np.load(source/'physics.npz') as p:
    def position(t):
        idx,=np.flatnonzero(np.isclose(p['time'],t,atol=1e-9,rtol=0))
        return p['qpos'][idx,address:address+3]
    audit=[]
    for row in records:
        t,u=row['t']
        actual=position(u)-position(t)
        errors=[1000*float(np.linalg.norm(actual-pair['surface_delta_base_m'])) for pair in row['pairs']]
        audit.append(dict(camera=row['camera'],t=row['t'],actual_mm=(1000*actual).tolist(),error_mm=errors))
(out/'audit.json').write_text(json.dumps(audit,allow_nan=False))
print(len(records),sum(len(r['pairs']) for r in records),'all pairs, four invalid controls rejected')
