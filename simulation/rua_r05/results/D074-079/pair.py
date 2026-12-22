import json,sys
from pathlib import Path
import numpy as np
from rua_r05.signal_history import check
from r01_a11_score import SIDE
cases=json.loads(Path(__file__).with_name('results.json').read_bytes())
out={}
for z in cases:
    r=Path(sys.argv[1])/z['run']
    hist=z['verified']['turns']
    first=hist[1]
    check(first['step']==20 and hist[0]['kind']=='review_at','read')
    px=np.load(r/'frame-20.npz')['agentview'][216,145].tolist()
    # Original historical watcher area, post-run cross-check only, never passed to policy.
    times=[v['step'] for v in hist]
    c=list(map(json.loads,(r/'control/audit.jsonl').open()))
    rows=list(map(json.loads,(r/'evaluation/a11.jsonl').open()))
    post=[v for v in rows if v['time']>=next(i['time'] for i in rows if i['terminal'] and round(i['time']*20)==81)]
    def supported(v):
        return not v['objects']['19']['links'] and {SIDE[g] for g,b,y in v['fingers'] if b==19 and y}=={0,1}
    w=json.load((r/'2.wire').open())
    out[z['tag']]=dict(source_steps=times,rgb=px,steps=c[-1]['end'],fresh_in_pick=first['captured_and_ready_during_pick'],
        final_in_pick=hist[-1]['captured_and_ready_during_pick'],post_lift_samples=len(post),
        post_lift_not_free_opposed=sum(not supported(v) for v in post),
        frame20_sha256=first['visible_image_payload'],visible_read=w['messages'][2:-1])
baseline=json.loads((Path(__file__).parent.parent/'D058-065/pairs.json').read_bytes())
for z,i in zip(cases,[59,60,62,63,64,65],strict=True):
    item=out[z['tag']]
    item['baseline']=key=f'R05D{i:03}'
    item['pixel_match']=item['frame20_sha256']==baseline[key]['frame20_sha256']
    item['signed_dx_mm']=1000*z['object_delta_after_handoff_m'][0]
    item['direction_match']=item['signed_dx_mm']*(1 if z['condition']=='cue' else -1)>0
print(json.dumps(out,indent=2))
