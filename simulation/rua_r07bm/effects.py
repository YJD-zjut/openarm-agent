"""Independent offline OpenArm mediation audit, not imported by the reader or fixture."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation


PADS = {'openarm_right_left_finger_collision', 'openarm_right_right_finger_collision'}


def read(p):
    return json.loads(p.read_bytes())


def lines(p):
    return list(map(json.loads,p.read_bytes().splitlines()))


def sha(b):
    return sha256(b).hexdigest()


def model_receipts(job, path, answer, decision):
    selected = answer['review']
    events = lines(path/(answer['index_id']+'.changes.jsonl'))
    stream = {e['state_id']:e for e in lines(path/'stream.jsonl')}
    sent = [e for e in events if e['event']=='tool_return']
    assert len(sent)==1 and sent[0]['request']==selected['request_id']
    assert sent[0]['ns'] <= decision['ns']
    source = stream[answer['selected_state']]
    assert source['revision']==answer['selected_revision'] and source['evidence']==answer['evidence']
    selected_ns = None
    receipts = []
    service = job/'service'
    records = read(service/'client-records.json')
    assert len(records)==len(list(service.glob('*.response.json')))==len(list(service.glob('*.wire.json')))
    for x in records:
        rid = x['request_id']
        q = read(service/(rid+'.wire.json'))
        r = read(service/(rid+'.response.json'))
        assert rid==q['client_request_id']==r['client_request_id'] and x['delivered']
        assert q['source']==r['source'] and r['description']==q['description']=='red block'
        assert not q['messages'] and not q['tools'] and not r['grasp_authorized']
        assert r['weights_sha256']==read(service/'ready.json')['revision']
        e=stream[q['source']['snapshot_id']]
        raw=(path/'stream'/e['file']).read_bytes()
        assert 'sha256:'+sha(raw)==e['evidence']
        pixels=b64decode(q['image_base64'],validate=True)
        assert sha(pixels)==q['image_sha256']==r['image_sha256']
        with np.load(BytesIO(raw),allow_pickle=False) as z:
            assert np.array_equal(np.asarray(Image.open(BytesIO(pixels))),z['rgb'])
            assert int(z['capture_ns'])==e['captured_ns']
            assert json.loads(str(z['body']))['state_id']==e['state_id']
        with np.load(BytesIO(b64decode(r['probability_npz_base64'],validate=True)),allow_pickle=False) as z:
            prob=z['probability']
            assert sha(prob.astype('<f4').tobytes())==r['probability_array_sha256']
        assert e['published_ns']<=x['start_ns']<=x['end_ns']
        receipts.append(dict(id=rid,step=e['revision'],image=sha(pixels),inference_s=r['inference_s'],
                             peak_B=r['gpu_peak_allocated_bytes'],start_ns=x['start_ns'],end_ns=x['end_ns']))
        if rid==selected['request_id']:
            assert e==source and selected_ns is None and selected['image_sha256']==sha(pixels)
            assert float(prob.max())==selected['peak_response']
            assert x['end_ns']<=selected['decoded_ns']<=sent[0]['ns']
            selected_ns=x['end_ns']
    assert selected_ns
    latest = stream[answer['latest_state']]
    assert latest['revision']==answer['through_revision']==sent[0]['published']
    assert answer['authorization'] is None and answer['historical'] and not answer['executed']
    assert answer['producer_task']['index']==0 and answer['consumer_task']['index']==1
    release = read(job/'professional-release.json')
    assert not release['worker_same_birth_alive'] and release['bridge_exit']==0
    return dict(receipts=receipts, used=selected['request_id'], source_publication_ns=source['published_ns'],
                latest_publication_ns=latest['published_ns'], last_visible_s=latest['time_s'],
                selected_s=source['time_s'], selected_revision=source['revision'],
                selected_image_sha=selected['image_sha256'], review=selected['peak_response'],
                contact_edges=answer['sampled_edges'], requested_ns=sent[0]['requested_ns'],
                ready_vs_read_ms=(selected_ns-sent[0]['requested_ns'])*1e-6,
                delivery_ms=(sent[0]['ns']-sent[0]['requested_ns'])*1e-6, index_ns=answer['index_ns'],
                issued_after_read=sum(r['start_ns']>sent[0]['ns'] for r in receipts),
                camera='d415', host_read_ns=sent[0]['ns'])


def audit(job):
    run=(job/'run').read_text().strip()
    p=Path('runs')/run
    events=read(p/'events.json')
    calls={c['i']:c for c in events['calls']}
    spec=read(job/'intervention.json')
    body=read(p/'registration.json')
    assert body['config_sha']==spec['config'] and body['code']==read(job/'request')['source']
    assert events['termination']=='stop' and all(c['schema'] for c in calls.values())
    assert all(read(path).get('synthetic') for path in p.glob('*.response.json'))
    op=read(p/'operations.json')
    for i,o in zip([4,8][:len(op)],op,strict=True):
        assert o['attempt_id']==calls[i]['result']['attempt_id'] and o['status']==calls[i]['result']['status']
        sent=read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls'][0]['function']
        assert sent['name']==o['tool']
        if i==8:
            intent=json.loads(sent['arguments'])
            assert intent==o['intent'] and intent['snapshot_id']==calls[7]['result']['snapshot_id']
            assert intent['after_operation']==calls[7]['result']['operation_number']==1
    assert not any(o.get('partial') or o.get('halted') or o.get('execution_unknown') for o in op)
    a=calls[6]['result']
    msg,=[x for x in read(p/'7.request.json')['messages'] if x.get('tool_call_id')==calls[6]['id']]
    assert json.loads(msg['content'])==a
    decisions=lines(job/'decisions.jsonl')
    model=model_receipts(job,p,a,decisions[7])
    layout=read(p/'layout.json')
    stages=read(p/'stages.json')
    first,=events['research_followups']
    assert first['operation_number']==1
    with np.load(p/'physics.npz',allow_pickle=False) as f:
        times=f['time']
        end=int(np.searchsorted(times,events['sim_s']+1e-9,side='right'))
        upto=int(np.searchsorted(times,first['sim_s']+1e-9,side='right'))
        initial=int(np.searchsorted(times,stages[0]['initial_time']-1e-9))
        start=initial if times[initial]<=stages[0]['initial_time']+1e-9 else initial-1
        h=sha256()
        for k in ('time','qpos','qvel','ctrl'):
            h.update(f[k][:upto].tobytes())
        xyz=f['qpos'][:end,layout['block0']:layout['block0']+3]
        m=layout['block1']
        marker=f['qpos'][:end,m:m+7]
        passive=len(times)-end
        assert end>upto-1 and np.all(np.diff(times)>0)
    contacts=read(p/'contacts.json')
    assert len(contacts)==len(times)
    hit=[{link for pair in pairs if 'block0' in pair for link in pair} for pairs in contacts[:end]]
    carried=[i for i in range(start,end) if PADS<=hit[i] and 'front_table' not in hit[i]]
    support=[]
    for i in reversed(range(start,end)):
        if 'front_table' not in hit[i] or PADS & hit[i]:
            break
        support.append(i)
    release=[s for s in stages if s['label']=='release']
    retreats=[s for s in stages if s['label'].startswith('withdraw')]
    withdraw=None
    if release and retreats:
        assert release[-1]['finished_time']<=retreats[0]['initial_time']+1e-8
        p0,p1=[np.asarray(x)[:3,3] for x in (release[-1]['actual_tcp'],retreats[-1]['actual_tcp'])]
        withdraw=(p1-p0).tolist()
    marker_contact=[i for i in range(start,end) if any(
        'block1' in pair and 'front_table' not in pair for pair in contacts[i])]
    out=dict(run=run, job=job.name, version=body['code'], spec=spec, developer=True, llm_requests=0,
        inherited_model_label=body['model'], receipt=model, ops=[[o['tool'],o['status']] for o in op],
        request_read=decisions[6], trigger=decisions[7], placement=decisions[8] if len(decisions)>8 else None,
        wall_s=events['wall_s'], setup_s=events['setup_s'], sim_s=events['sim_s'], samples_excluding_passive=end,
        passive_excluded=passive, prefix_count=upto, prefix_state_sha256=h.hexdigest(),
        physics_sha=sha((p/'physics.npz').read_bytes()), contacts_sha=sha((p/'contacts.json').read_bytes()),
        prefix_contacts_sha=sha(json.dumps(contacts[:upto]).encode()),
        start_xyz=xyz[start].tolist(), end_xyz=xyz[-1].tolist(),
        rise_m=float(xyz[start:,2].max()-xyz[start,2]),
        bilateral_free_samples=len(carried), bilateral_at_goal_change=PADS<=hit[upto-1] and 'front_table' not in hit[upto-1],
        bilateral_end=PADS<=hit[-1] and 'front_table' not in hit[-1],
        marker_other_contact_samples=len(marker_contact), marker_span_m=np.ptp(marker[start:,:3],axis=0).tolist(),
        net_xyz_m=(xyz[-1]-xyz[start]).tolist(), releases=len(release),withdraw_m=withdraw,
        supported_s=float(times[end-1]-times[support[-1]]) if support else 0.,
        support_span_m=np.ptp(xyz[support],axis=0).tolist() if support else None)
    # Independent of the detected point. Marker truth is never passed to the caller.
    # Some old fixtures inherited 'ordinary'. The controller-independent
    # intervention trace determines the physical condition, never a mode name.
    marks=lines(p/'fixture.jsonl')
    cmd=read(job/'request')['argv']
    entry = 'rua_r07cm.late' if 'rua_r07cm.late' in cmd else 'rua_r07bm.transfer'
    planned=cmd[cmd.index(entry)+3]
    assert len(marks) in (1,2) and abs(marks[0]['t']-1.5)<1e-8
    if len(marks)==2:
        assert abs(marks[1]['t']-4)<1e-8 and marks[1]['after']==marks[0]['before']
    if marks[0]['before']==marks[0]['after']:
        actual='constant'
    else:
        assert np.argmax(marks[0]['after'][:3])==0
        assert np.argmax(marks[0]['before'][:3])==dict(block1=1,block0=2)[spec['geom']]
        actual='other' if spec['geom']=='block0' else 'stays' if len(marks)==1 else 'pulse'
    out.update(planned=planned, actual_material=actual, intervention_matched=planned==actual,
               material_records=marks)
    if actual in ('pulse','stays'):
        centre=marker[start,:3]-np.array([0,.12,0])
        q=marker[start,3:]
        local=Rotation.from_quat(np.roll(q,-1)).inv().apply(xyz[-1]-centre)
        out.update(target_xy=centre[:2].tolist(), error_xy_m=float(np.linalg.norm(xyz[-1,:2]-centre[:2])),
                   centre_inside_marker_footprint=bool(np.max(np.abs(local[:2]))<=.025))
    print(job.name, 'ops',out['ops'], 'signal',a['selected_revision'], 'peak',model['review'],
          'n',len(model['receipts']), 'rise',out['rise_m'],'err',out.get('error_xy_m'),
          'support',out['supported_s'],'withdraw',withdraw,flush=True)
    return out


def main(labels):
    out=Path(os.environ['R04_OUTPUT'])
    records={}
    for label in labels:
        records[label]=audit(out.parent/('M05-R07'+label))
        (out/(label+'.json')).write_text(json.dumps(records[label],indent=2,allow_nan=False))
    for x,y in (('BL1','BL2R'), ('BL3','BL4'), ('BL2R','BL8'), ('BL4','BL9')):
        if x not in records or y not in records:
            continue
        for k in ('prefix_count','prefix_state_sha256','prefix_contacts_sha','spec'):
            assert records[x][k]==records[y][k], (x,y,k)
        if y in ('BL8','BL9'):
            assert records[x]['receipt']['selected_image_sha']==records[y]['receipt']['selected_image_sha']
            print(x,y,'same full physics',records[x]['physics_sha']==records[y]['physics_sha'],flush=True)


if __name__=='__main__':
    main(sys.argv[1:])
