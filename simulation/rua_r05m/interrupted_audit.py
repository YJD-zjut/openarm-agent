"""Local-only evidence for interrupted native trials. Does not contact any service."""
import base64
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile

import numpy as np


def sha(b):
    return hashlib.sha256(b).hexdigest()


def inspect(run, output):
    def read(name):
        return json.loads((run / name).read_bytes())
    events = read('events.json')
    req = sorted(int(f.name.split('.')[0]) for f in run.glob('*.request.json')
                 if f.name.split('.')[0].isdigit())
    assert req == list(range(len(events['requests'])))
    reply = [read(f'{i}.response.json') for i in req]
    assert len({r['client_request_id'] for r in reply}) == len(req)
    assert events['termination'] == 'delivery_unknown' and reply[-1]['delivery'] == 'unknown'
    assert reply[-1].get('usage') is None and not reply[-1].get('choices')
    actions, accepted, seen, tools = [], [], set(), Counter()
    for i, r in enumerate(reply):
        w = read(f'{i}.request.json')
        assert events['requests'][i]['usage'] == r.get('usage')
        if r['delivery'] == 'unknown':
            assert i == req[-1]
            continue
        assert r['delivery'] == 'reply_received'
        u = r['usage']
        assert len(r['token_ids']) == u['completion_tokens']
        assert u['prompt_tokens'] + u['completion_tokens'] == u['total_tokens']
        calls = r['choices'][0]['message'].get('tool_calls') or []
        nxt = read(f'{i+1}.request.json')['messages']
        for c in calls:
            cid = c['id']
            assert cid not in seen
            seen.add(cid)
            tool = c['function']['name']
            tools[tool] += 1
            args = json.loads(c['function']['arguments'])
            receipt, = [a for a in events['calls'] if a['id'] == cid]
            assert receipt['tool'] == tool and receipt['i'] == i
            record = receipt['result']
            sent = [json.loads(m['content']) for m in nxt if m.get('role') == 'tool'
                    and m.get('tool_call_id') == cid]
            if tool == 'execute_robot_action':
                row = dict(turn=i, request=args, status=record.get('status'),
                           dispatched=record.get('dispatched'), error=record.get('error'),
                           next_request_contains_receipt=bool(sent),
                           next_request_delivery_known=reply[i+1]['delivery']=='reply_received')
                if args.get('gripper_command') == 'close':
                    sample = read(args['contact_ref']+'.selection.json')
                    assert args['snapshot_id'] == sample['source']['snapshot_id']
                    row.update(center_source=sample['center_source'],
                               center_present=sample['assumed_center_base_m'] is not None)
                    assert record['dispatched'] is False
                actions.append(row)
            if tool == 'segment_view':
                rid = record['segmentation_request_id']
                stem = 'semantic-'+rid
                src = read(stem+'.request.json')
                ident = read(stem+'.accepted.json')['identity']
                result = read(stem+'.response.json')
                assert src['client_request_id'] == result['client_request_id'] == ident['request_id'] == rid
                assert ident['run_id'] == src['run_id'] == run.name
                assert result['bridge_request_id'] == ident['bridge_id']
                assert result['weights_sha256'] == ident['model_revision']
                assert result['description'] == args['description'] == src['description']
                assert src['source'] == result['source']
                png = (run/(args['snapshot_id']+args['camera']+'.png')).read_bytes()
                assert src['image_sha256'] == sha(png) == result['image_sha256']
                assert base64.b64decode(src['image_base64'], validate=True) == png
                payload = base64.b64decode(result['masks_npz_base64'], validate=True)
                assert payload == (run/(stem+'.npz')).read_bytes()
                masks = np.load(io.BytesIO(payload), allow_pickle=False)['masks']
                assert masks.dtype == np.bool_ and len(masks) == result['instances']
                assert sha(masks.tobytes()) == result['mask_array_sha256']
                assert sent and sent[0]['segmentation_request_id'] == rid
                accepted.append(dict(turn=i, identity=ident, query=args, instances=len(masks),
                    next_request_reply=reply[i+1]['delivery'], image_sha256=sha(png),
                    mask_sha256=sha(masks.tobytes()), seconds=result['inference_s']))
    assert seen == {c['id'] for c in events['calls']}
    assert len(accepted) == len(list(run.glob('semantic-*.request.json')))
    assert all(c['i'] < req[-1] for c in events['calls'])
    trace = np.load(run/'physics.npz',allow_pickle=False)
    t, q = trace['time'], trace['qpos']
    contacts = read('contacts.json')
    assert len(t) == len(q) == len(contacts) and np.all(np.diff(t)>0)
    start = min(read(f.name)['measurement']['time_s'] for f in run.glob('*.body.json'))
    end = events['sim_s']
    idx = np.flatnonzero((t>=start-1e-10)&(t<=end+1e-10))
    assert abs(t[idx[0]]-start)<1e-8
    pads = {'openarm_right_left_finger_collision','openarm_right_right_finger_collision'}
    objects = {}
    for key, a in read('layout.json').items():
        xyz=q[idx,a:a+3]
        touch=[{z for pair in contacts[i] if key in pair for z in pair} for i in idx]
        objects[key]=dict(max_rise_m=float(xyz[:,2].max()-xyz[0,2]),
            last_rise_m=float(xyz[-1,2]-xyz[0,2]),
            sampled_pad_contact=sum(bool(n & pads) for n in touch),
            sampled_opposed_unsupported=sum(pads<=n and 'front_table' not in n for n in touch))
    ops=read('operations.json')
    assert len(ops) == sum(row['status']=='completed' for row in actions)
    report=dict(run=run.name, termination=events['termination'], elapsed_s=events['wall_s'],
        requests=len(req), complete_replies=len(req)-1, unknown=reply[-1],
        known_usage={k:sum(r['usage'][k] for r in reply[:-1]) for k in
                     ('prompt_tokens','completion_tokens','total_tokens')},
        self_tool_offered_turns=sum(any(f['function']['name']=='body_geometry' for f in
            read(f'{i}.request.json')['tools']) for i in req),
        tool_calls=tools, actions=actions, semantic=accepted, registered_operations=len(ops),
        start_sim_s=start, decision_end_sim_s=end, last_sample_s=float(t[idx[-1]]),
        excluded_later_samples=int((t>end+1e-10).sum()), sampled_objects=objects,
        physical_steps_added=0, model_calls_added=0, server_terminal=None,
        scope='Client archive only. Attempted last request does not prove server acceptance, '
              'generation, delivery or use. No late result dispatched. Contact samples do not '
              'exclude unsampled transients. No automatic cognitive supervision.')
    (output/'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    with tarfile.open(output/'raw.tar.xz','x:xz',preset=3) as archive, (output/'index.tsv').open('x') as index:
        for f in sorted(run.rglob('*')):
            if not f.is_file():continue
            local=f.relative_to(run)
            print(sha(f.read_bytes()),f.stat().st_size,local,sep='\t',file=index)
            if f.suffix in {'.json','.jsonl','.png'} or f.name=='physics.npz' or f.name.startswith('semantic-'):
                archive.add(f,arcname='runs/'+run.name+'/'+str(local))
    print(json.dumps({k:report[k] for k in ('termination','complete_replies','known_usage',
                                           'registered_operations','sampled_objects')}))


if __name__ == '__main__':
    inspect(Path(sys.argv[1]), Path(os.environ['R04_OUTPUT']))
