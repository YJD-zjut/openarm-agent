"""Independent S029 temporal effects, wire accounting and delivered image audit."""
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys

from PIL import Image


def main(root):
    source = Path(root)
    p = source / 'raw/82a0586f941b40f5b920596fb03d7b9a'
    events = [json.loads(s) for s in next(p.glob('?'*32 + '.jsonl')).read_text().splitlines()]
    contacts = [json.loads(s) for s in (p/'evaluation/a11.jsonl').read_text().splitlines()]
    controls = [json.loads(s) for s in (p/'control/audit.jsonl').read_text().splitlines()]
    pre = {e['turn']: e for e in events if e['kind']=='preflight'}
    delivered = {e['wire'] for e in events if e['kind']=='delivery' and e['accepted_response']}
    exchange = []
    active_ids = set()
    for turn in range(1,78):
        raw = (p/f'{turn}.wire').read_bytes()
        wire = json.loads(raw)
        response_raw = (p/f'{turn}.response').read_bytes()
        response = json.loads(response_raw)
        usage = response['usage']
        digest = hashlib.sha256(raw).hexdigest()
        assert digest == pre[turn]['wire'] and digest in delivered
        assert usage['prompt_tokens'] == pre[turn]['expected']
        assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
        assert 0 <= usage['completion_tokens'] <= wire['max_tokens']
        assert response['model']=='qwen4'
        goals = [m['content'] for m in wire['messages'] if m['role']=='user'
                 and isinstance(m.get('content'),str) and m['content'].startswith('Active goal (')]
        assert len(goals)==1
        goal = json.loads(goals[0].split(': ',1)[1].split('\nInitial goal (history):',1)[0])
        active_ids.add(goal['event_id'])
        exchange.append(dict(turn=turn,wire_sha256=digest,
                             response_sha256=hashlib.sha256(response_raw).hexdigest(),usage=usage,
                             active_goal_event_id=goal['event_id']))
    assert len(active_ids)==2
    assert sum(x['usage']['total_tokens'] for x in exchange)==1473930
    initial = next(r for r in contacts if r['key'][0]=='init' and r['terminal'])
    milestones = []
    norm = lambda xs: math.sqrt(sum(v*v for v in xs))
    for body, end in ((19,146),(21,307),(21,421)):
        audits = [c for c in controls if c['end']<=end and c['receipt']['execution']!='init']
        keys = {c['receipt']['execution'] for c in audits}
        rows = [r for r in contacts if r['key'][0] in keys]
        assert rows
        origin = initial['objects'][str(body)]['xyz']
        held = [r for r in rows if {f[0] for f in r['fingers'] if f[1]==body and f[2]}>={15,17}
                and not r['objects'][str(body)]['links']]
        assert held
        tail=[]
        for r in rows[::-1]:
            if set(r['objects'][str(body)]['links'])!={1} or any(f[1]==body for f in r['fingers']):break
            tail.append(r)
        assert tail
        final = rows[-1]['objects'][str(body)]['xyz']
        delta = [final[i]-origin[i] for i in range(3)]
        rise = max(r['objects'][str(body)]['xyz'][2]-origin[2] for r in held)
        assert rise>.03 and (delta[1]<-.05 if body==19 else delta[1]>.05)
        lastkey = audits[-1]['receipt']['execution']
        retreat = [r for r in rows if r['key'][0]==lastkey]
        assert not any(r['fingers'] for r in retreat)
        milestones.append(dict(body=body,through_control_step=end,
                               max_bilateral_free_rise_m=rise,delta_from_original_initial_m=delta,
                               table_without_finger_tail_s=tail[0]['time']-tail[-1]['time'],
                               last_segment_tcp_displacement_m=norm([retreat[-1]['tcp'][i]-retreat[0]['tcp'][i] for i in range(3)]),
                               final_receipt=audits[-1]['receipt']))
    steps=sum(c['receipt']['steps'] for c in controls)
    scans=sum(c['scans'] for c in controls)
    assert steps==511 and scans==12775
    last=controls[-1]['receipt']
    assert last['status']=='unknown' and last['steps']==6
    assert last['first']['sample']==[6,13] and last['first']['reason']=='release support lost'
    assert last['stop_confirmed'] is None
    first=next(r for r in contacts if r['key'][0]==last['execution'] and r['index']==[6,13])
    at=next(i for i,e in enumerate(events) if e['kind']=='dispatch' and e['execution']==last['execution'])
    assert not any(e['kind']=='dispatch' for e in events[at+1:])
    assert events[-1]['kind']=='end' and events[-1]['unknown'] and events[-1]['locked']

    def request(turn):
        return json.loads((p/f'{turn}.response').read_bytes())['choices'][0]['message']['tool_calls']

    def receipt(turn,cid):
        wire=json.loads((p/f'{turn}.wire').read_bytes())
        found=[json.loads(m['content']) for m in wire['messages'] if m.get('tool_call_id')==cid]
        assert len(found)==1
        return found[0]

    def pictures(turn):
        wire=json.loads((p/f'{turn}.wire').read_bytes())
        result=[]
        for m in wire['messages']:
            if not isinstance(m.get('content'),list):continue
            text='\n'.join(c.get('text','')for c in m['content'] if c['type']=='text')
            for c in m['content']:
                if c['type']=='image_url':
                    raw=base64.b64decode(c['image_url']['url'].split(',',1)[1],validate=True)
                    with Image.open(io.BytesIO(raw)) as im:shape=list(im.size)
                    result.append(dict(raw=raw,caption=text,shape=shape))
        return result

    image_call,=request(46)
    assert image_call['function']['name']=='plan_image'
    image_result=receipt(47,image_call['id'])
    assert image_result['status']=='read' and not image_result['new_capture'] and not image_result['executed']
    assert image_result['execution_authorization'] is None
    image=(p/image_result['image_path']).read_bytes()
    assert hashlib.sha256(image).hexdigest()==image_result['image_sha256']
    assert any(pic['raw']==image for pic in pictures(47))
    record=next(e['record'] for e in events if e['kind']=='workspace_plan' and e['record']['ref']==image_result['ref'])
    assert (record['snapshot'],record['state'])==(image_result['source_snapshot_id'],image_result['source_state_id'])
    next_call,=request(47)
    assert next_call['function']['name']=='execute_plan'
    assert json.loads(next_call['function']['arguments'])['ref']==image_result['ref']
    batch=request(64)
    assert {c['function']['name']for c in batch}=={'sensor_history','last_receipt'}
    batch_receipts=[receipt(65,c['id']) for c in batch]
    assert all(r['status']=='read' for r in batch_receipts)
    history_call,=request(65)
    assert history_call['function']['name']=='sensor_history'
    assert json.loads(history_call['function']['arguments'])==dict(step=510)
    history_result=receipt(66,history_call['id'])
    assert history_result['status']=='read' and history_result['action_snapshot'] is False
    historic=[pic for pic in pictures(66) if pic['caption'].startswith('Historical only. Sensor capture; no action snapshot.')]
    assert len(historic)==2
    manifest={s[66:]:s[:64]for s in (source/'originals.sha256').read_text().splitlines()}
    frame_hash=manifest[p.name+'/r05-frame-510.npz']
    assert history_result['source']['evidence']=='sha256:'+frame_hash
    assert history_result['source']['step']==510
    missing_npz=not (p/'r05-frame-510.npz').exists()
    data=dict(contributor='Monitor',peer_fixed='67e2a1aa',run=p.name,exchanges=exchange,
              tokens=1473930,steps_including_init=steps,prescan_count=scans,
              physical_milestones=milestones,distinct_goal_event_ids=sorted(active_ids),
              milestones_are_not_final_task_score=True,last_receipt=last,
              first_release_anomaly=dict(time=first['time'],index=first['index'],
                  blue=first['objects']['21'],fingers=first['fingers'],error=first['error']),
              no_dispatch_after_last_unknown=True,plan_image_actual_delivered=image_result,
              subsequent_selected_ref=image_result['ref'],isolated_batch_actual_receipts=batch_receipts,
              historical_delivery=dict(receipt=history_result,
                  actual_wire66_images=[dict(sha256=hashlib.sha256(pic['raw']).hexdigest(),shape=pic['shape'])for pic in historic],
                  original_npz_sha256=frame_hash,source_npz_missing=missing_npz,
                  independent_npz_pixel_equality_verified=False),
              final_answer=json.loads((p/'77.response').read_bytes())['choices'][0]['message']['content'],
              model_calls=0,physics_steps=0,
              scope='Independent raw ledger/contact/control/wire/PNG comparison. Provided subset '
              'does not contain frame510 NPZ, so claimed NPZ-to-wire pixel equality remains unverified. '
              'Recorded PNG delivery and next action are not proof of correct visual understanding or causal benefit. '
              'Temporal physical effects do not erase later failures; same goal ID is continuation, not a new task. '
              'Repeated behavior cause remains unknown; no whole-trajectory supervision or score change, no new simulation.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(data,indent=2))
    print('S029 raw milestones, all77 exchanges, actual feedback/images and missing NPZ boundary reconciled')


if __name__=='__main__':main(sys.argv[1])
