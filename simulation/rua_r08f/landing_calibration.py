"""F325. Passive lateral translation. No commands, policy or task score."""
from dataclasses import asdict
from pathlib import Path
import json
import os
import numpy as np
from backend import put
from general09 import patches
from rua_r08m.effects import solve,read
from .desktop import local_actor
from .impulse import scheduled,START_MS
from .drift_probe import frame
from .upstream.frame_diff import SceneChangeMonitor
from .target_track import PatchTrack
from .clearance_view import distance_mm,polygon


def run(job,ticks):
    base=local_actor('samples','receipts','seeded',workspace='coder')
    cfg=base.setup()[0]
    s=scheduled(base.sim_class,1,ticks)(cfg)
    refs=[]
    times=[1000,1250,1500,1750,2000]
    put(job/f'{ticks}-start.json',dict(run=s.run.name,ticks=ticks))
    try:
        for t in times:
            s.step(t-round(s.d.time*1000))
            refs.append(s.get_robot_snapshot()['snapshot_id'])
            assert not s.locked and not s.ops and not s.stages
    finally:
        s.close()
    p=s.run
    events=[json.loads(x) for x in (p/'environment.jsonl').read_text().splitlines()]
    assert [v['t_ms']for v in events]==list(range(START_MS,START_MS+ticks))
    assert all(v['run']==p.name and v['body']==1 and v['base_N_Nm']==[1.,0,0,0,0,0] for v in events)
    mon=SceneChangeMonitor()
    readings=[]
    for i,(k,t) in enumerate(zip(refs,times,strict=True)):
        f,at=frame(p,k)
        assert round(at*1e3)==t
        v=patches(f,'d415',members=(masks:=[]))
        if not i:
            roots=[PatchTrack(f,k,j,x,masks[j]) for j,x in enumerate(v) if not x['edge']]
        # The upstream carrying mode disables depth jumps to exclude the hand.
        # No segmentation oracle. Compare its unmodified detector to measured tops.
        alert=mon.check(f[0],t,depth_m=f[1],is_carrying=True)
        contours=[polygon(x) for x in v]
        readings.append(dict(sid=k,sample_s=at,monitor=asdict(alert),
            tracks=[a.observe(f,k,at) for a in roots],patches=v,
            target_to_rectangle_mm=distance_mm([.355,-.037],contours),
            control_to_rectangle_mm=distance_mm([.3,-.15],contours)))
    # Evaluation only, after capture.
    out={}
    with np.load(p/'physics.npz') as z:assert np.all(z['ctrl']==z['ctrl'][0])
    for name,g in solve(p).items():
        assert len(g)==times[-1]
        a=g[START_MS-1]['xyz']
        out[name]=dict(initial=a,final=g[-1]['xyz'],dx_mm=1000*(g[-1]['xyz'][0]-a[0]),
            pad_ticks=sum(bool(v['pad_pairs']) for v in g),
            other_ticks=sum(bool(v['n_other']) for v in g),
            off_table_ticks=sum(not v['table'] for v in g[START_MS:]),final_table=g[-1]['table'])
    return dict(run=p.name,ticks=ticks,readings=readings,physical=out)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF325'
    rows=[run(job,n) for n in (35,135)]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),rows=rows,
        scope='Passive, no arm command. Height and location hypotheses compared to post-run poses.'),
        allow_nan=False,indent=1))
