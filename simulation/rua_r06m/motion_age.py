"""Post-run observer. Never project evaluation poses into runtime observations."""
import os,json,hashlib
from pathlib import Path
import numpy as np

out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06MOVEREAD1'
root=Path('runs')/(job/'run').read_text()
manifest=json.loads((out.parent/'I01-R06MVERIFY1/sha.json').read_bytes())
for name in ('layout.json','stream.jsonl','physics.npz','window.json'):
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==manifest[name]
def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))
frames=lines(root/'stream.jsonl')
assert all(e['run']==root.name and e['clock']=='local_monotonic' for e in frames)
assert all(a['captured_ns']<b['captured_ns'] and a['time_s']<=b['time_s'] for a,b in zip(frames,frames[1:]))
def last_by(clock,ns):
    return max((e for e in frames if e[clock]<=ns),key=lambda x:x['revision'])
def address(e):
    return dict(revision=e['revision'],t=e['time_s'],state=e['state_id'])
times=[]
for (i,end),p in zip(lines(job/'saved.jsonl'),lines(job/'packets.jsonl'),strict=True):
    q=p['source']
    e=frames[q['archive']['revision']-1]
    assert p['cursor']==i and q['state_id']==e['state_id'] and e['captured_ns']==q['capture_ns']
    assert e['published_ns']<=p['read_ns']<=p['prepared_ns']<=end
    nex=next((f for f in frames if f['captured_ns']>end),None)
    clocks={k:address(last_by('published_ns',v)) for k,v in
            [('read',p['read_ns']),('saved',end)]}
    times.append(dict(index=i,source=address(e),wall_s=(end-q['capture_ns'])/1e9,
                     published=clocks,observed_by_save=address(last_by('captured_ns',end)),
                     next_observation=address(nex) if nex else None))
(out/'publication.json').write_text(json.dumps(times,indent=2))
addr=json.loads((root/'layout.json').read_bytes())['block0']
(out/'layout.json').write_bytes((root/'layout.json').read_bytes())
with np.load(root/'physics.npz',allow_pickle=False) as ar:
    time=ar['time']
    xyz=ar['qpos'][:,addr:addr+3]
# Final frame falls between the 10 ms physics rows. Bind its exact
# controller window to both archived exposures, never snap to the nearest.
from .window_alignment import exact
w=json.loads((root/'window.json').read_bytes())
tail=[*w['T0'],w['T1'],w['T2']]
for e in frames[-2:]:
    path=root/'stream'/e['file']
    assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest['stream/'+e['file']]
    with np.load(path,allow_pickle=False) as ar:body=json.loads(str(ar['body']))
    assert type(body['joints']) is list and len(body['joints'])==18
    terminal=exact(e,dict(body,joints={'position':body['joints']}),tail)
    assert terminal is not None and terminal['sample']==int(np.searchsorted(time,terminal['t']))
    assert len(body['joints'])==addr
    (out/(e['camera']+'-body.json')).write_text(json.dumps(body))
(out/'window.json').write_bytes((root/'window.json').read_bytes())
time=np.insert(time,terminal['sample'],terminal['t'])
xyz=np.insert(xyz,terminal['sample'],terminal['qpos'][addr:addr+3],axis=0)
assert np.all(np.diff(time)>0)
def at(t):
    idx,=np.flatnonzero(time==t)
    return int(idx)
report=[]
for row in times:
    src=row['source']
    a=at(src['t'])
    b=at(row['observed_by_save']['t'])
    c=at(row['next_observation']['t']) if row['next_observation'] else None
    delta=np.linalg.norm(xyz-xyz[a],axis=1)*1000
    y=row['published']['saved']
    report.append(dict(index=row['index'],capture_s=src['t'],already_sampled_s=float(time[b]),
        lag_published_s=y['t']-src['t'],sampled_change_mm=float(delta[b]),
        published_change_mm=float(delta[at(y['t'])]),
        min_change_over_sample_bracket_mm=None if c is None else float(delta[b:c+1].min()),
        max_change_over_sample_bracket_mm=None if c is None else float(delta[b:c+1].max())))
(out/'result.json').write_text(json.dumps(report,indent=2))
for r in report:
    print(r['index'],*[round(r[k],3) if r[k]!=None else '-' for k in list(r)[1:]])
