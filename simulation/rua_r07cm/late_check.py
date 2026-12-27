"""Post-exit C-M01/02 transport, physical effect and cost reconciliation.

No simulator or professional calls. B audit verifies the attached request,
response array, synthetic consumer, snapshot, write and contact history. Read
raw packets separately to recompute coverage, comparable samples and ranking.
"""
from io import BytesIO
import json
import os
from pathlib import Path
import sys

import numpy as np

from rua_r07bm.effects import audit, lines, read, sha
from rua_r07m.panda import one


OUT=Path(os.environ['R04_OUTPUT'])


def visual(path, inputs, target, tile, desired):
    signatures, scores, info = [], [], []
    zero = None
    for m in inputs:
        raw = (path/'stream'/m['file']).read_bytes()
        assert 'sha256:'+sha(raw)==m['evidence'] and m['camera']=='d415'
        with np.load(BytesIO(raw),allow_pickle=False) as f:
            assert int(f['capture_ns'])==m['captured_ns']
            rgb,z,K,T=(f[key] for key in ('rgb','z','K','T'))
            body = json.loads(str(f['body']))
            assert body['state_id']==m['state_id'] and body['time_s']==m['time_s']
        signatures.append(sha(b''.join(t.tobytes() for t in (rgb,z,K,T))))
        if zero is None:
            zero = rgb,z,K,T
        assert np.array_equal(K,zero[2]) and np.array_equal(T,zero[3])
        x,y=target
        # Visible radiometry only, no segmentation or fixture masks.
        near=rgb[y-2:y+3,x-2:x+3]
        info.append([m['revision'],m['time_s'],*np.median(near,axis=(0,1)).tolist()])
        if tile:
            a,b,c,d = tile
            interest=np.s_[b:d,a:c]
            delta=rgb[interest].astype(float)-zero[0][interest]
            znew=z[interest]
            valid=np.isfinite(znew)&np.isfinite(zero[1][interest])&(znew>0)&(zero[1][interest]>0)
            # Independently computed in float64; allow for B weight's float32.
            norm=(znew.astype(float)-zero[1][interest]) * np.sqrt(K[0,0]*K[1,1]) / znew
            weights=np.where(valid,1/(1+norm**2),0.)
            scores.append(float(np.mean(weights*(delta.max(axis=2)-delta.min(axis=2)))))
    if tile:
        assert np.allclose(scores,desired,rtol=1.e-5,atol=1.e-7)
    return dict(signatures=signatures,target_center_rgb=info,recomputed_local=scores)


def check(label):
    job=OUT.parent/('M05-R07C'+label)
    record=audit(job)
    assert record['intervention_matched']
    path=Path('runs')/record['run']
    events=read(path/'events.json')
    calls={c['i']:c for c in events['calls']}
    args=lines(job/'decisions.jsonl')
    index=args[1]['args']
    read_args=args[6]['args']
    answer=calls[6]['result']
    assert not index['prefetch'] and 'description' not in index and 'focus' not in index
    assert read_args['description']==answer['review']['query']=='red block'
    assert all(d['mode']==args[0]['mode'] for d in args)
    timeline=lines(path/(answer['index_id']+'.changes.jsonl'))
    assert timeline[0]['event']=='attach' and timeline[0]['query'] is None
    inputs=lines(path/'stream.jsonl')
    assert [x['revision'] for x in inputs]==list(range(1,len(inputs)+1))
    n=answer['through_revision']
    prefix=inputs[:n]
    bounds=lines(job/'bounds.jsonl')
    work=one(b for b in bounds if b['tool']=='execute_grasp_attempt')
    lookup=one(b for b in bounds if b['tool']=='read_motion_index')
    first=one(b for b in bounds if b['tool']=='watch_camera')
    for r in prefix:
        b = work if r['revision']>1 else first
        assert b['start']<=r['captured_ns']<=r['published_ns']<=b['end']
    assert work['end']<lookup['start'] and lookup['before']==lookup['after']==work['after']
    assert answer['initial_task']==answer['latest_task']==answer['producer_task']==answer['index_task']
    receipt=record['receipt']
    assert len(receipt['receipts'])==1
    clip=receipt['receipts'][0]
    assert lookup['start'] <= clip['start_ns'] <= clip['end_ns'] <= lookup['end'] <= args[7]['ns']
    # The later task cannot be conveyed to the caller by premature handoff.
    follow,=events['research_followups']
    for turn in (0,1,2,3,4,5,6):
        m=read(path/f'{turn}.request.json')['messages']
        assert (follow['task'] in [b.get('content') for b in m])==(turn==6)
    if record['spec']['support_flash_s']:
        flash=lines(path/'background.jsonl')
        a,b=flash
        assert np.allclose([a['t'],b['t']],record['spec']['support_flash_s'],rtol=0,atol=1e-8)
        assert a['before']==b['after'] and a['after']==b['before'] and a['before']!=a['after']
        record['optical_flash']=flash
    surfaces=calls[2]['result']['surfaces']['d415']
    target=one(t for t in surfaces if np.argmax(t['rgb'])==1)
    x,y = map(round,target['uv'])
    projection=answer.get('projection')
    expected=None
    tile=None
    if projection:
        assert projection['focus']==read_args['focus']==dict(revision=1,x=x,y=y)
        assert projection['first_evidence']==prefix[0]['evidence']
        assert projection['prepared']==index['prepare_spatial']
        location=one(v for v in timeline if v['event']=='location')
        tile=projection['xyxy_half_open']
        assert tile[0]<=x<tile[2] and tile[1]<=y<tile[3]
        expected = [v['change'] for v in location['scores']]
        assert np.argmax(expected)+1==answer['selected_revision']==location['selected']
    image=visual(path,prefix,(x,y),tile,expected)
    started=[r for r in bounds if r['tool']=='place_on_support']
    if started:
        assert len(started)==1 and args[7]['tool']=='get_robot_snapshot'
        assert started[0]['start']>=args[8]['ns'] and started[0]['before']==lookup['after']
    indexed=[x for x in timeline if x['event']=='indexed']
    assert len(indexed)>=n and all(a['sample']['camera_evidence']==b['evidence']
                                   for a,b in zip(indexed,prefix))
    start_to_write=(started[0]['start']-lookup['start'])*1.e-6 if started else None
    after_task=(started[0]['start']-args[6]['ns'])*1.e-6 if started else None
    record.update(visual=image,focus=projection,mode=args[0]['mode'],pixel=[x,y],
        global_peak_revision=answer['peak_revision'],selected=answer['selected_revision'],
        measured=answer['review']['regions'],comparison=answer['comparison'],
        timing=dict(inside_control=sum(work['start']<=v['ns']<work['end'] for v in indexed),
            prefix_available_before_read=sum(v['ns']<lookup['start'] for v in indexed),
            publications=n,tail_indexed=len(indexed)-n, read_ms=(lookup['end']-lookup['start'])*1e-6,
            clip_ms=(clip['end_ns']-clip['start_ns'])*1e-6, inference_s=clip['inference_s'],
            query_to_write_ms=start_to_write,task_to_write_ms=after_task,
            read_advanced_sim_s=lookup['after']-lookup['before'],
            release=read(job/'professional-release.json')))
    (OUT/(label+'.json')).write_text(json.dumps(record,indent=2,allow_nan=False))
    return record


def main(ids):
    records={i:check(i) for i in ids}
    pairs=[]
    for a,b,same in [('L1R','L2',False),('L2','L3',True),('L6','L5',False),
                     ('L5','L4',True),('L8','L9',False)]:
        if a not in records or b not in records:
            continue
        x,y=records[a],records[b]
        for k in ('prefix_count','prefix_state_sha256','prefix_contacts_sha','spec'):
            assert x[k]==y[k],(a,b,k)
        assert x['visual']['signatures']==y['visual']['signatures']
        pair=dict(a=a,b=b,body_contact_prefix=True,rgbd=True,
            same_selected=x['receipt']['selected_image_sha']==y['receipt']['selected_image_sha'],
            same_full_physics=x['physics_sha']==y['physics_sha'],
            same_full_contacts=x['contacts_sha']==y['contacts_sha'],
            read_ms=[v['timing']['read_ms'] for v in (x,y)],
            handoff_ms=[v['timing']['task_to_write_ms'] for v in (x,y)],
            wall_s=[v['wall_s'] for v in (x,y)])
        if same:
            assert pair['same_selected'] and x['visual']==y['visual']
        pairs.append(pair)
        print(a,b,'same selected',pair['same_selected'],'full',pair['same_full_physics'],
              'timing',pair['read_ms'], pair['handoff_ms'],pair['wall_s'], flush=True)
    (OUT/'pairs.json').write_text(json.dumps(pairs,indent=2,allow_nan=False))


if __name__=='__main__':
    main(sys.argv[1:])
