"""Reconcile historical *observation* readbacks separately from motion-time frames.

No replay of model decisions or control. The ledger and agent outputs are
insufficient without the subsequent accepted wire and matching pixel tensors.
"""
from collections import Counter
from base64 import b64decode
import json
from io import BytesIO
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from rua_r07m.panda import cost, one, sha, opposed
from rua_r07bm.cross import rows, exposure, save
from .panda_region import subset, quarantined


def photos(message):
    parts=message.get('content')
    if not isinstance(parts,list):
        return
    label=parts[0].get('text','')
    prefix='Historical only. '
    if not label.startswith(prefix+'{"snapshot":'):
        return
    snapshot=json.loads(label[len(prefix):])['snapshot']
    pics=[]
    for p in parts:
        if p['type']=='image_url':
            pre,b=p['image_url']['url'].split(',',1)
            assert pre=='data:image/png;base64'
            png=b64decode(b,validate=True)
            rgb=np.asarray(Image.open(BytesIO(png)))
            assert rgb.shape==(384,384,3)
            pics.append(dict(png=sha(png),pixels=sha(rgb.tobytes())))
    assert len(pics)==2
    return snapshot,pics


def readback(ev,raw,reg):
    group={}
    totals=Counter()
    sources={s['snapshot_id']:s for s in ev['sample']}
    print('registered snapshots',len(sources),flush=True)
    history=[]
    for turn,(pre,d,charge) in enumerate(zip(ev['preflight'],ev['delivery'],ev['charge'],strict=True),1):
        wb=raw[str(turn)+'.wire']
        rb=raw[str(turn)+'.response']
        request=json.loads(wb)
        response=json.loads(rb)
        assert pre['turn']==charge['turn']==turn and sha(wb)==pre['wire']==d['wire']
        assert d['accepted_response'] and charge['status']==200 and pre['wall_ns']<=d['wall_ns']
        assert pre['spent']==totals['tokens']
        totals.update(cost(request,response,pre['expected'],'low'))
        assert charge['spent']==totals['tokens']
        tools={x['function']['name']:x['function'] for x in request['tools']}
        calls=one(response['choices'])['message'].get('tool_calls') or []
        assert {'past_view','sensor_history'}<=set(tools)
        assert ('overview' in tools['sensor_history']['parameters']['properties']) == reg['history_gallery']
        ms=request['messages']
        group[turn]=dict(wire=sha(wb),response=sha(rb),preflight=pre['wall_ns'],receipt=d['wall_ns'],
                images=pre['images'], tools=[c['function']['name'] for c in calls], offered_both=True)
        indices=[]
        for c in calls:
            func=c['function']
            if func['name']=='past_view':
                indices.append((c['id'],json.loads(func['arguments'])['index']))
            assert func['name']!='sensor_history'
        if not indices:
            continue
        nxt=json.loads(raw[str(turn+1)+'.wire'])['messages']
        last=max(n for n,m in enumerate(nxt) if m['role']=='assistant')
        current=nxt[last]
        assert [x['id'] for x in current['tool_calls']]==[x['id'] for x in calls]
        fresh=nxt[last+1:]
        pairs=list(filter(None,map(photos,fresh)))
        print('outgoing',turn,indices,'historical dual images in next wire',len(pairs),flush=True)
        for (cid,idx),(snap,pair) in zip(indices,pairs,strict=True):
            feedback=one(x for x in fresh if x.get('tool_call_id')==cid)
            assert json.loads(feedback['content'])==dict(status='read',historical=True,index=idx)
            e=one(v for v in ev['receipt'] if v['call_id']==cid)
            assert e['result']==json.loads(feedback['content'])
            assert d['wall_ns']<=e['wall_ns']<=ev['preflight'][turn]['wall_ns']
            sid=snap['snapshot_id']
            src=sources[sid]
            z=exposure(raw,src)
            assert src['state']['id']==snap['state_id']
            assert src['wall_ns']<=pre['wall_ns']
            assert [v['pixels'] for v in pair]==[
                sha(z[k].tobytes()) for k in ('agentview','robot0_eye_in_hand')]
            history.append(dict(call=cid,source_index=src['source_index'],snapshot=sid,step=src['state']['steps'],
                capture_evidence_event=src['id'],query_turn=turn,request_index=idx,
                receipt_wall_ns=e['wall_ns'],accepted_wire=turn+1,pictures=pair))
    assert not ev['sensor_request'] and not ev['gallery_prepared']
    print(totals,'verified queries',len(history),'unique',
          len({x['snapshot'] for x in history}),flush=True)
    return dict(cost=totals,turns=group,historical=history, motion_archive_requests=0)


def main(version,tag):
    run,raw,manifest,reg,ev,events=subset(tag,version)
    print(tag,reg['code'],reg['source'],reg['sensor_stream'],reg['history_gallery'],flush=True)
    assert reg['source']=='autonomous' and reg['sensor_stream']
    assert reg['task']==one(ev['current_user_task'])['task']
    assert reg['history_gallery'] is False and tag=='R07S207'
    report=dict(source=reg['code'],tree=reg['worktree_status'],run=run,archive=manifest,
                task=reg['task'],end=events[-1], registration_version=version)
    report.update(readback(ev,raw,reg),gallery_enabled=reg['history_gallery'])
    save(tag+'_visual.json',report)
    clock=rows(raw['clock.jsonl'])
    ops=rows(raw['control/audit.jsonl'])
    assert events[-1]['unknown'] and events[-1]['locked']
    p,_=quarantined(raw,ops,clock)
    samples=rows(raw['evaluation/a11.jsonl'])
    p.update(opposed_samples=sum(opposed(s) for s in samples),
             max_box_displacement_m=float(max(np.linalg.norm(np.subtract(s['objects']['19']['xyz'],
                 p['start']['xyz'])) for s in samples[ops[0]['scans']:])),
             facts=[dict(facts=s['facts'],key=s['key'],action=s['action'],time=s['time']) for s in samples if s['terminal']],
             statuses=Counter(e['result'].get('status','') for e in ev['receipt']),
             renderer=[e for e in clock if e['kind'].startswith('renderer')])
    assert [e['execution'] for e in ev['dispatch']]==[o['receipt']['execution'] for o in ops[1:]]
    assert [e['execution'] for e in ev['boundary']]==[o['receipt']['execution'] for o in ops[1:-1]]
    assert p['operations'][ev['dispatch'][-1]['execution']]['receipt']['status']=='unknown'
    for entry in report['historical']:
        turn=entry['accepted_wire']
        accepted=report['turns'][turn]['receipt']
        upcoming=[e for e in ev['dispatch'] if e['wall_ns']>=accepted]
        entry['first_later_dispatch']=upcoming[0]['execution'] if upcoming else None
    print('steps',p['steps'],'opposed',p['opposed_samples'],'last',ops[-1]['receipt'],'max shift',p['max_box_displacement_m'])
    print('terminal facts',[(e['action'],e['facts']['empty']) for e in p['facts']],flush=True)
    save(tag+'_physical.json',dict(physics=p,reads=report['historical']))


if __name__=='__main__':
    main(*sys.argv[1:])
