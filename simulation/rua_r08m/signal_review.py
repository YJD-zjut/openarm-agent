"""Independent R08 signal/control review. Evaluator-only, not imported by live policy."""
from io import BytesIO
from itertools import product
import json
import os
from pathlib import Path
import sys
import traceback

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from .west_review import evidence,describe
from rua_r07bm.cross import ledger,rows,exposure
from rua_r07m.panda import frames,main_wires,one,sha,signal,CAMERAS
from rua_r07cm.dispatch_history import trace,inputs,gallery


def frustum(z,obj,cam):
    # Convex 3D box + pinhole inequalities, no labels or colour thresholds.
    if not {cam+'_K',cam+'_T'}<=set(z):
        return dict(projection='not_available',keys=list(z))
    R=Rotation.from_quat(np.roll(obj['quat'],-1)).as_matrix()
    pts=np.array(obj['xyz'])+np.asarray(list(product([-.025,.025],repeat=3)))@R.T
    P=np.c_[pts,np.ones(len(pts))]@np.linalg.inv(z[cam+'_T']).T
    proj=P[:,:3]@z[cam+'_K'].T
    depth=proj[:,2]
    height,width=z[cam].shape[:2]
    left,right,top,bottom=proj[:,0],width*depth-proj[:,0],proj[:,1],height*depth-proj[:,1]
    excluded=[k for k,v in zip(('behind','left','right','above','below'),
                               (depth,left,right,top,bottom)) if v.max()<0]
    uv=proj[:,:2]/depth[:,None]
    return dict(near_far_m=[depth.min(),depth.max()],outside_planes=excluded,
                projected_bounds_if_in_front_px=[uv.min(0).tolist(),uv.max(0).tolist()]
                    if depth.min()>0 else None)


def run(root,out):
    tag=root.name
    name,raw,index,reg,ev,history=ledger(tag,root)
    task=one(ev['current_user_task'])
    assert task['task']==reg['task']
    assert reg['source']=='autonomous' and not history[-1]['unknown']
    ops=rows(raw['control/audit.jsonl'])
    data=rows(raw['evaluation/a11.jsonl'])
    clock=rows(raw['clock.jsonl'])
    commands=evidence(ev,history,ops,data)
    phys=describe(data[ops[0]['scans']:])
    center=data[ops[0]['scans']]['objects']['21']['xyz']
    ref=frames(raw,clock,center)
    costs,turns,calls,echoes=main_wires(raw,ev,task,ref)
    owner,controls=trace(ev,ops,raw,clock,turns,calls,ref,False,inspect_zero=True)
    assert len(owner)==len(ref)
    print(tag,'calls,frames,clock',costs['requests'],len(ref),len(controls),flush=True)
    photos=inputs(raw,turns)
    # Check geometry at each packet's own simulated time, not the initial or
    # nominal pose. Keep duplicate terminal entries if the pose repeats.
    by_time={}
    for sample in data:
        by_time.setdefault(round(sample['time'],6),sample['objects']['21'])
    delivered={}
    for k,x in ref.items():
        with np.load(BytesIO(raw[f'r05-frame-{k}.npz']),allow_pickle=False)as z:
            ob=by_time[round(x['sim_s'],6)]
            geo={cam:frustum(z,ob,cam)for cam in CAMERAS}
            sig=signal(z,ob['xyz'])
            if tag=='R08S010' and k==65:
                for cam in CAMERAS:
                    Image.fromarray(z[cam]).save(out/f'{k}-{cam}.png')
            pairs=[n for n,pics in photos.items() if turns[n]['preflight_ns']>=x['publish_ns']
                    and set(x['image_sha256'])<={img[2]for img in pics}]
            delivered[k]=dict(auto=x['main_turns'],pair_by_pixels=pairs,signal=sig,
                              frustum=geo,hashes=x['image_sha256'],source=x['evidence'],t=x['sim_s'])
    reads=[]
    for g in ev['gallery_prepared']:
        key=g['call_id']
        call=calls[key]
        assert call['tool']=='sensor_history'
        receipt=gallery(g,call['args'],owner,raw,ref,photos,echoes,turns,name)
        t=call['turn']
        subsequent=[n for n,r in turns.items() if n>t and n in receipt['accepted_after'] and
                  any(v.get('tool_call_id')==key for v in json.loads(raw[str(n)+'.wire'])['messages'])]
        reads.append(dict(call=key,requested=t,at=subsequent[:1],camera=g['camera'],ids=g['grid']['steps'],
                          raster=g['grid']['image_sha256'],past_exposures=receipt['prior'],
                          prepared_ns=g['ready_ns'],samples=receipt['pixels']))
    snapshots=[]
    for event in ev['sample']:
        z=exposure(raw,event)
        global_hash=sha(z['agentview'].tobytes())
        snapshots.append(dict(step=event['state']['steps'],snapshot=event['snapshot_id'],
            sensor=signal(z,center),wire=[n for n,pics in photos.items()if any(img[2]==global_hash for img in pics)]))
    manual=[]
    for key,call in calls.items():
        if call['tool']!='sensor_history' or 'step' not in call['args']:
            continue
        k=call['args']['step']
        manual.append(dict(turn=call['turn'],step=k,echo=echoes[key][0] if key in echoes else None,
                   matched=[j for j in delivered.get(k,{}).get('pair_by_pixels',[])if j>call['turn']]))
    observed=[u for u in clock if u['kind']=='input']
    assert [x['step']for x in observed]==list(range(ops[0]['end']+1,ops[-1]['end']+1))
    for c in controls:
        record=one(r for r in ev['latest_window'] if r.get('execution')==c['execution'])
        c['call_return_ns']=record['returned_ns']
        c['accepted_ns']=turns[c['turn']]['accepted_ns']
        c['model_request_ns']=turns[c['turn']]['preflight_ns']
        c['next_request_ns']=turns[c['turn']+1]['preflight_ns']
        c['prepared_ns']=[g['ready_ns']for g in record['stages']]
    order=dict(images=sum(e['images']for e in turns.values()),
          preflight_overlap=sum(any(e['preflight_ns']<c['call_return_ns']and e['accepted_ns']>c['first_control_ns']
                                    for e in turns.values()) for c in controls if c['ctrl_steps']),
          ready_before_return=sum(any(x<c['call_return_ns'] for x in c['prepared_ns'])for c in controls))
    return dict(tag=tag,run=name,code=reg['code'],index=index,task=task['task'],usage=costs,commands=commands,
                physical=phys,controls=controls,window=order,frame_delivery=delivered,reads=reads,
                manual=manual,snapshots=snapshots,coverage_notes=len(ev['coverage_note']),
                answer=one(ev['answer'])['text'],end=history[-1],
                gallery_occurrences=len(reads),unique_rasters=len({g['raster']for g in reads}),
                n_integrator=sum(q['scans']for q in ops))


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    failures=[]
    for arg in sys.argv[1:]:
        try:
            root=Path(arg)
            info=run(root,out)
            path=out/(root.name+'.json')
            path.write_text(json.dumps(info,allow_nan=False,indent=2))
            print(root.name,info['usage'],info['window'],info['gallery_occurrences'],flush=True)
        except Exception:
            failures.append(Path(arg).name)
            traceback.print_exc()
    if failures:
        raise SystemExit(','.join(failures))
