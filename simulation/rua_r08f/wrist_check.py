"""F217: evaluate optical evidence in sealed approaches without running any action."""
from hashlib import sha256
import json
from math import dist
from pathlib import Path
import numpy as np
from general09 import Body,patches
from rua_r08m.effects import read
from .drift_probe import frame
from .follow import pixels
from .target_track import SurfaceServo
from .upstream.steering import SteeringChannel


def margin(uv):
    return float(min(uv.min(),([640,480]-uv).min()))


def inspect(i):
    ref=Path(f'rua_r08f/OF{i}/report.json')
    source=read(ref)
    p=Path('runs',source['run'])
    assert source['termination']=='stop' and (Path('runs/r08-jobs')/source['job']/'exit').read_text().strip()=='0'
    trace=[json.loads(x) for x in (p/'runtime.jsonl').read_text().splitlines()]
    out=dict(report_sha256=sha256(ref.read_bytes()).hexdigest(),attempts=[])
    for op in read(p/'operations.json'):
        rows=[x['sample'] for x in trace if x['event']=='surface_sample' and x['attempt']==op['attempt_id']]
        if not rows:
            continue
        sid,j=rows[0]['anchor'],rows[0]['index']
        initial,at=frame(p,sid)
        a=patches(initial,'d415',members=(members:=[]))
        servo=SurfaceServo(initial,sid,j,a[j],members[j],SteeringChannel(),rapid=True)
        result=dict(attempt=op['attempt_id'],anchor=sid,source_samples=len(rows),
                    old_stop_s=next((v['sim_s'] for v in rows if v['status']=='invalidated'),None),
                    new_stop_s=None)
        out['attempts'].append(result)
        for v in rows:
            key=v['evidence_id']
            f,src=pixels(p,key)
            assert src['public']['sim_s']==v['sim_s']>=at and src['public']['attempt_id']==op['attempt_id']
            fresh=servo.observe(f,key,v['sim_s'])
            if servo.channel.has_pending():
                assert fresh['status']=='invalidated'
                result.update(new_stop_s=v['sim_s'],at_change={k:fresh[k] for k in
                             ('evidence_id','nearer','farther','invalid','rays','raw','reason')})
                break
            assert fresh['status']==v['status']
        if not servo.proposal or 'alignment' not in op:
            continue
        wrist=op['alignment']['snapshot_id']
        cam=np.array(read(p/(wrist+'.json'))['frames']['d435']['T_base_optical'])
        item=servo.proposal['item']
        delta=np.subtract(item['top'],servo.initial)
        shifted=cam.copy()
        shifted[:3,3]+=delta
        seen=read(p/(wrist+'.surfaces.json'))['d435']
        result.update(wrist=wrist,source_frame=servo.proposal['frame'],
                      predicted_margin_before_px=margin(Body.project_patch(item,cam)),
                      predicted_margin_after_px=margin(Body.project_patch(item,shifted)),
                      observed_delta_mm=(delta*1000).tolist(),seen=[
                          dict(edge=b['edge'],top_difference_mm=1000*dist(item['top'],b['top']),
                             span_difference_mm=1000*float(np.max(abs(np.sort(item['span'])-np.sort(b['span'])))))
                          for b in seen])
    return out


if __name__=='__main__':
    assert __debug__
    print(json.dumps({i:inspect(i) for i in range(213,217)},indent=2,allow_nan=False))
