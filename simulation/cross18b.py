"""Post-hoc actor measurement vs evaluator XY. Does not feed decisions."""
from vision18b import *
from route17c import Auto
from unified10 import Scene
import tempfile
from types import SimpleNamespace
import hashlib
for row in map(json.loads,(R/'V18.audit.jsonl').read_text().splitlines()):
    i=int(row['key'][1:])
    p=folder(i)
    d=np.load(p/'1.npz')
    dist={}
    with tempfile.TemporaryDirectory() as t:
        sim=SimpleNamespace(snap='a',scene=Scene(),data=d,items={},run=Path(t),scene_inliers17=True)
        for j in (15,28,41):
            try:
                obj=Auto.measure(sim,'agentview','candidate',first(j)['box'],'a')
                k,v=min(((k,np.linalg.norm(np.subtract(obj['center_xy_m'],o['start'][:2]))) for k,o in row['objects'].items()),key=lambda z:z[1])
                dist[j]=[k,round(v*1000,2)]
            except ValueError as ex:dist[j]=str(ex)
    snaps=[]
    for c in read(p/'events.json')['calls']:
        z=c['result']
        if 'snapshot_id' not in z:continue
        snaps.append([z['steps']]+[hashlib.sha256((p/(z['snapshot_id']+cam+'.png')).read_bytes()).hexdigest() for cam in ('agentview','robot0_eye_in_hand')])
    print(json.dumps(dict(i=i,nearest_mm=dist,snapshots=snaps)))
