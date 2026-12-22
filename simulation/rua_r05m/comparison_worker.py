"""Short diagnostic pairs only, identical inputs/model, no robot action dispatch."""
import json,os,time,sys
from pathlib import Path
from rua_r05m import worker

def compare(req,i,native,proc,net,device,dtype,stops,cap):
    import torch
    clean=dict(req);identity=clean.pop('_monitor')
    values={};seconds={}
    order=('baseline','observed') if i%2==0 else ('observed','baseline')
    for name in order:
        torch.cuda.synchronize();t=time.monotonic()
        values[name]=(worker.original(clean,i,native,proc,net,device,dtype,stops,cap) if name=='baseline' else worker.turn(req,i,native,proc,net,device,dtype,stops,cap))
        torch.cuda.synchronize();seconds[name]=time.monotonic()-t
    match={key:values['baseline'].get(key)==values['observed'].get(key) for key in ('token_ids','choices','error','stop','usage')}
    p=Path(os.environ['R05_PROGRESS_ROOT'])/identity['request_id']
    (p/'comparison.json').write_text(json.dumps(dict(order=order,seconds=seconds,match=match,baseline=values['baseline']),allow_nan=False))
    if not all(match.values()):raise ValueError('observer changed model output')
    return values['observed']
worker.base.turn=compare
if __name__=='__main__':worker.base.main(Path(sys.argv[1]),sys.argv[2])
