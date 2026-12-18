"""After-run only. Reconstruct audit from archived raw evidence, never from policy text."""
import gzip,json,math,sys,tempfile
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_a11_score import evidence,SIDE,read
from r01_d046 import digest

def score(tag):
    d=Path('r03c_data')/tag
    cmds=read(d/'control/audit.jsonl')
    n=len(read(d/'evaluation/trace.jsonl'))
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'evaluation'
        f.mkdir()
        (f.parent/'control').symlink_to((d/'control').resolve())
        (f/'trace.jsonl').symlink_to((d/'evaluation/trace.jsonl').resolve())
        for k in ('boundary','a11'):
            (f/(k+'.jsonl')).write_bytes(gzip.decompress((d/(k+'.jsonl.gz')).read_bytes()))
        assert (f/'boundary.jsonl').read_bytes()==(d/'control/audit.jsonl').read_bytes()
        if any(a['error'] or a['errors'] or a['receipt']['status']!='segment_finished' for a in cmds):
            return dict(steps=n,verified=None,stop=cmds[-1]['receipt']['status'])
        rows=evidence(f,n,[digest(a) for a in cmds])
    start=next(i for i,x in enumerate(rows) if x['terminal'])
    rows=rows[start:]
    obj=lambda x:x['objects']['19']
    base=obj(rows[0])['xyz']
    def held(x):
        return {SIDE[a] for a,j,ok in x['fingers'] if ok and j==19}=={0,1}
    def rot(x):
        return Rotation.from_quat(np.roll(obj(x)['quat'],-1))
    end=rows[-1]
    vertical=(rot(end)*rot(rows[0]).inv()).apply([0,0,1])[2]
    tilt=math.degrees(math.acos(np.clip(vertical,-1,1)))
    dx=obj(end)['xyz'][0]-base[0]
    peak=max((obj(r)['xyz'][2]-base[2] for r in rows if held(r) and not obj(r)['links']),default=None)
    releases=[i for i,r in enumerate(rows) if r['terminal'] and r['action']=='release']
    result=dict(steps=n,peak_opposed_air_m=peak,dx_m=dx,tilt_deg=tilt,releases=len(releases),verified=False)
    if not releases:return result
    i=releases[-1]
    supported=all(set(obj(r)['links'])=={1} and not r['fingers'] for r in rows[i:])
    dist=lambda r:math.dist(r['tcp'],obj(r)['xyz'])
    away=dist(end)-dist(rows[i])
    tail=sum(not r['terminal'] for r in rows[i:])//25
    result.update(tail_steps=tail,short_observation=tail<12,supported=supported,away_m=away,
                  verified=bool(peak is not None and peak>.03 and dx<=-.05 and tilt<=10 and supported and away>=.03))
    return result

if __name__=='__main__':print(json.dumps({t:score(t) for t in sys.argv[1:]},indent=2))
