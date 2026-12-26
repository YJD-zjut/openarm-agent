"""Read-only physical and optical reconciliation. No controller/policy imports."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import numpy as np
from PIL import Image

OUT = Path(os.environ['R04_OUTPUT'])
REG = ['cue', 'other', 'late', 'same', 'cue']


def get(p):
    return json.loads(p.read_bytes())


def sha(data):
    return sha256(data).hexdigest()


def rows(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def queries(job, wire, src, review):
    service = job/'professional-service'
    records = get(service/'client-records.json')
    result = get(job/'professional.json')
    release = get(job/'professional-release.json')
    assert len(records) == 2 and not release['worker_same_birth_alive'] and not release['bridge_exit']
    question, label, image = wire['messages'][1]['content']
    data = b64decode(image['image_url']['url'].split(',')[1], validate=True)
    assert json.loads(question['text'])['sample']['time_s'] == src['sim_s']
    assert not wire['tools'] and json.loads(review['text']) == result
    metrics = {}
    clock = review['send_ns']
    for n, (row, phrase) in enumerate(zip(records, ('blue cube','red cube'), strict=True), 1):
        rid = row['request_id']
        rq = get(service/(rid+'.wire.json'))
        rep = get(service/(rid+'.response.json'))
        ident = get(service/(rid+'.identity.json'))
        assert ident == row['identity'] and ident['request_id'] == rid == rq['client_request_id'] == rep['client_request_id']
        assert ident['service_id'] == ident['run_id'] == job.name and release['worker_pid'] == ident['worker_pid']
        assert rep['bridge_request_id'] == ident['bridge_id'] and rep['weights_sha256'] == ident['model_revision']
        assert row['delivered'] and clock <= row['start_ns'] < row['end_ns'] <= review['reply_ns']
        clock = row['end_ns']
        assert rq['description'] == rep['description'] == phrase and rep['device'] == 'cpu'
        assert b64decode(rq['image_base64'], validate=True) == data and sha(data) == rq['image_sha256'] == rep['image_sha256']
        assert rq['source'] == rep['source'] == {'label':label['text'],'sim_s':src['sim_s']}
        assert row['forward_index'] == rep['forward_index'] == n
        with np.load(BytesIO(b64decode(rep['probability_npz_base64'],validate=True))) as z:
            p = z['probability']
        assert sha(p.tobytes()) == rep['probability_array_sha256']
        mask = p >= .5
        count = int(mask.sum())
        assert result[phrase] == dict(request=rid,maximum=float(p.max()),pixels=count,image_sha256=sha(data))
        metrics[phrase] = dict(request=rid,pixels=count,inference_s=rep['inference_s'],
                               input_tensor=rep['input_tensor_sha256'],probability=sha(p.tobytes()))
    return np.asarray(Image.open(BytesIO(data))),metrics


def motion(root, ops, w):
    with np.load(root/'physics.npz') as a:
        t = a['time']
        addr = get(root/'layout.json')['block0']
        xyz = a['qpos'][:,addr:addr+3]
        n = int(np.searchsorted(t, w['T0'][0]['t'], side='right'))
        prefix = {k:a[k][:n] for k in a.files}
    contacts = get(root/'contacts.json')
    assert len(contacts) == len(t) and np.allclose(np.diff(t),.01)
    assert w['T1'] == w['T0'][-1] and not w['interrupted']
    first, end, follow = [np.array(z['qpos'][addr:addr+3]) for z in (w['T0'][0],w['T1'],w['T2'])]
    fingers = {'openarm_right_'+side+'_finger_collision' for side in ('right','left')}
    def pairs(c):
        return {b if a=='block0' else a for a,b in c if 'block0' in (a,b)}
    def both(c):
        return pairs(c) == fingers
    def tcp(x):
        return np.array(x['tcp_pose']['T_base_tcp'])[:3,3]
    for i,op in enumerate(ops):
        after = op['actual_after']
        ref = w['T0'][i]
        assert ref['operation'] == after['operation_number'] == op['operation_number'] == i+1
        assert ref['t'] == after['sim_time'] and not ref['locked'] and after['run_id']==root.name
        assert op['status']=='completed' and not op['partial'] and not op['halted']
        if i:
            assert op['actual_before']['sim_time']==w['T0'][i-1]['t']
    ts = w['T0'][0]['t']
    assert n == w['T0'][0]['sample'] and t[n-1] <= ts < t[n]
    prefix['grasp_endpoint'] = np.asarray(w['T0'][0]['qpos'])
    delta = tcp(ops[-1]['actual_after']) - tcp(ops[0]['actual_after'])
    rest = xyz[n:]
    return dict(grasp_end_s=ts,end_s=w['T1']['t'],tail_s=w['T2']['t'],
        first_sample_s=t[0],lift_from_first_mm=1000*(first[2]-xyz[0,2]),
        sampled_start_z_m=xyz[0,2],grasp_center_m=first.tolist(),end_center_m=end.tolist(),
        min_after_grasp_lift_mm=1000*(rest[:,2].min()-xyz[0,2]),
        physical_samples=len(t),prefix_samples=n,post_bilateral_only=sum(map(both,contacts[n:])),
        post_samples=len(rest),terminal_bilateral_only=[both(x['contacts']) for x in (w['T0'][0],w['T1'],w['T2'])],
        suffix_tcp_mm=(delta*1000).tolist(),suffix_object_mm=((end-first)*1000).tolist(),
        follow_object_mm=((follow-end)*1000).tolist(),
        prefix_contact_sha=sha(json.dumps(contacts[:n]).encode())),prefix


def check(i):
    job = OUT.parent/f'M05-R06REV{i}'
    meta = get(job/'result.json')
    run = (job/'run').read_text()
    root = Path('runs')/run
    assert meta['run']==run and meta['case']==REG[i-1] and meta['mode']==('serial' if i==5 else 'overlap')
    assert meta['developer'] and meta['termination']=='stop' and meta['all_valid']
    assert get(job/'request')['source'].startswith('2dc18610') and (job/'exit').read_text().split()[-1]=='0'
    entry, = meta['reviews']
    folder = root/'motion-reviews'/entry['id']
    begin,src,wire,response,review,end = [get(folder/(s+'.json')) for s in ('start','source','request','response','review','return')]
    events = get(root/'events.json')
    ops = get(root/'operations.json')
    windows = get(root/'window.json')
    assert events['motion_reviews']==[entry] and len(windows['T0'])==len(ops)
    assert run==begin['run']==src['run'] and begin['review_id']==entry['id']==review['review_id']
    assert begin['mode']==meta['mode'] and begin['operation']==src['state']['operation_count']==1
    assert end['confirmed'] and end['attempt']==ops[0]['attempt_id'] and end['returned_s']==ops[0]['actual_after']['sim_time']
    command = json.loads(get(root/'3.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
    assert command.pop('during_motion')==begin['request'] and command==ops[0]['intent']
    assert sha(json.dumps(command,sort_keys=True,separators=(',',':')).encode())==begin['command']
    assert review['text']==response['choices'][0]['message']['content'] and review['authorization'] is None
    assert review['reference']==begin['reference']==src['reference']
    assert review['status']=='opinion' and review['evidence']==src['evidence']
    stream = rows(root/'stream.jsonl')
    row = next(x for x in stream if x['captured_ns']>begin['start_ns'] and x['time_s']>=begin['start_s']+1.4)
    assert row['revision']==review['revisions']['d415'] and row['state_id']==review['state']==src['state']['state_id']
    assert row['time_s']==src['sim_s'] and row['published_ns']==review['publication_ns']
    raw = (root/'stream'/row['file']).read_bytes()
    assert 'sha256:'+sha(raw)==row['evidence']==src['views']['d415']['evidence']
    pic,pro = queries(job,wire,src,review)
    with np.load(BytesIO(raw)) as data:
        assert np.array_equal(pic,data['rgb']) and int(data['capture_ns'])==row['captured_ns']
        assert json.loads(str(data['body']))==src['state']
        depth = data['z']
    calls = {x['id']:x for x in events['calls']}
    receipt = calls['dev-3']['result']
    m, = [x for x in get(root/'4.request.json')['messages'] if x.get('tool_call_id')=='dev-3']
    delivered = json.loads(m['content'])
    assert delivered['motion_review']==receipt['motion_review'] and delivered['attempt_id']==end['attempt']
    advice = delivered['motion_review']
    assert advice['prefix_confirmed'] and advice['opinion']==review['text'] and advice['authorization'] is None
    activity = rows(root/'activity.jsonl')
    controls = [x for x in activity if x['kind']=='control_before_integration']
    assert [x['attempt'] for x in controls]==[x['attempt_id'] for x in ops]
    clocks = [begin['start_ns'],controls[0]['ns'],row['captured_ns'],row['published_ns'],review['send_ns'],
              review['reply_ns'],review['ready_ns'],entry['joined_ns']]
    assert clocks==sorted(clocks) and entry['returned_ns']==end['returned_ns']<=entry['joined_ns']
    visible = [n for n,x in pro.items() if x['pixels']]
    choice = None
    if len(visible)==1:
        dec = get(job/'decision.json')
        choice = .025 if visible[0]=='red cube' else -.025
        assert dec['chosen_y_m']==choice and dec['review']==entry['id'] and dec['source']==visible[0]
        assert dec['ns']>=entry['joined_ns'] and controls[1]['ns']>dec['ns']
        post = get(root/'4.response.json')['choices'][0]['message']['tool_calls'][0]['function']
        assert post['name']==ops[1]['tool']=='execute_robot_action'
        assert json.loads(post['arguments'])==ops[1]['intent'] and ops[1]['intent']['translation_m']==[0,choice,0]
        assert calls['dev-4']['result']['attempt_id']==ops[1]['attempt_id']
    else:
        assert not (job/'decision.json').exists() and len(ops)==1
    physical,prefix = motion(root,ops,windows)
    report = dict(run=run,case=meta['case'],mode=meta['mode'],developer=True,review=entry['id'],
        wall_s=events['wall_s'],sample_s=row['time_s'],image_sha=sha(pic.tobytes()),
        render_only_s=[x['sim_s'] for x in activity if x['kind']=='render_only'],
        clock_ns=clocks,return_ns=end['returned_ns'],decision_ns=None if choice is None else dec['ns'],
        next_control_ns=None if choice is None else controls[1]['ns'],chosen_y_m=choice,queries=pro,
        later_in_grasp=sum(review['ready_ns']<x['captured_ns']<end['returned_ns'] for x in stream),
        lead_to_tool_s=(end['returned_ns']-review['ready_ns'])/1e9,physical=physical)
    print(job.name,round(report['lead_to_tool_s'],3),choice,round(physical['lift_from_first_mm'],3),
          round(physical['suffix_object_mm'][1],3),physical['post_bilateral_only'],physical['post_samples'],flush=True)
    return report,pic,depth,prefix


def compare(a,b):
    x,y=a[0],b[0]
    d = np.abs(a[1].astype(int)-b[1].astype(int))
    return dict(same_exposure_time=x['sample_s']==y['sample_s'],
        max_channel_difference=int(d.max()),changed_pixels=int(np.any(d>0,axis=2).sum()),
        mean_channel_difference=float(d.mean()),identical_depth=np.array_equal(a[2],b[2],equal_nan=True),
        same_physics={k:np.array_equal(v,b[3][k]) for k,v in a[3].items()},
        same_contacts=x['physical']['prefix_contact_sha']==y['physical']['prefix_contact_sha'])


if __name__=='__main__':
    data = [check(i) for i in range(1,6)]
    result = dict(cases=[v[0] for v in data],pairs={f'{i}-{j}':compare(data[i-1],data[j-1])
                  for i,j in [(1,5),(3,4),(1,4),(2,4)]})
    print(result['pairs']['1-5'])
    (OUT/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False))
