"""Cross-check all snapshots against actual wires and exercise a read-only view in isolation."""
from types import SimpleNamespace
from pathlib import Path
import sys,json,hashlib,os,base64,io
import numpy as np
from PIL import Image
from rua_r04b.review import SnapshotArchive
from rua_r04b.interval import Interval
from rua_perception.observation import Identity
from jsonschema import validate
class Review(SnapshotArchive,Interval):pass
out=Path(os.environ['R04_OUTPUT'])
def load(f):return json.loads(f.read_bytes())
def rgb(b):return np.array(Image.open(io.BytesIO(b))).tobytes()
def sha(b):return hashlib.sha256(b).hexdigest()
for tag in sys.argv[1:]:
    p=Path('runs')/(out.parent/('R04M-'+tag)/'log').read_text().split()[1]
    ops=load(p/'operations.json')
    sources={o['alignment']['snapshot_id']:o['operation_number'] for o in ops if 'alignment' in o}
    requests=sorted(p.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0]))
    hashes={};sid_seen={}
    bodies={f.name.split('.')[0]:load(f) for f in p.glob('*.body.json')}
    for i,req in enumerate(requests):
        raw=req.read_bytes()
        for sid in bodies:
            if sid.encode() in raw:sid_seen.setdefault(sid,i)
        for m in json.loads(raw)['messages']:
            if isinstance(m['content'],list):
                for item in m['content']:
                    if item.get('type')=='image_url':
                        b=base64.b64decode(item['image_url']['url'].split(',')[1])
                        hashes.setdefault(sha(rgb(b)),i)
    sim=SimpleNamespace(ops=ops,cameras_by_id={},snap=None,memory=SimpleNamespace(body=lambda sid:bodies[sid]))
    for sid,r in bodies.items():
        for cam in ('d415','d435'):
            ident=Identity(sid,sid,cam,r['measurement']['time_s'],'base','OpenArm MuJoCo')
            sim.cameras_by_id[sid,cam]=SimpleNamespace(identity=ident,rgb=np.array(Image.open(p/(sid+cam+'.png'))))
    exp=Review('change')
    _,api,_,_=exp.setup()
    exposed={t['function']['name']:t['function']['parameters'] for t in exp.tools_for(sim,api)}
    assert len(exposed)==len(api)
    def call(n,a):
        validate(a,exposed[n])
        return exp.call(sim,n,a,{})
    ledger=[]
    for row in call('snapshot_catalog',{})['frames']:
        sid,cam=row['snapshot_id'],row['camera']
        args=dict(snapshot_id=sid,camera=cam)
        r=call('review_snapshot',args)
        images=exp.images_for(sim,'review_snapshot',args,r)
        assert not r['action_snapshot'] and not r['executed'] and not r['new_observation'] and sim.snap is None
        b=base64.b64decode(images[1]['image_url']['url'].split(',')[1])
        assert sha(b)==r['sha256'] and rgb(b)==rgb((p/(sid+cam+'.png')).read_bytes())
        row.update(first_equal_rgb_wire=hashes.get(sha(rgb(b))),first_id_wire=sid_seen.get(sid),
                   op=sources.get(sid),png=sha(b),surfaces=[o['rgb'] for o in load(p/(sid+'.surfaces.json'))[cam]])
        if sid in sources:print(tag,len(requests),cam,row['sim_s'],row['first_id_wire'],row['first_equal_rgb_wire'],row['surfaces'])
        ledger.append(row)
    assert call('review_snapshot',dict(snapshot_id='different_episode',camera='d415'))['dispatched'] is False
    bodies[sid]['measurement']['time_s']+=1
    assert call('review_snapshot',args)['dispatched'] is False
    (out/(tag+'.json')).write_text(json.dumps(ledger))
