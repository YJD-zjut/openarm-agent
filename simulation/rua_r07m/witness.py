"""A03 opt-in developer witness only. Never imported by the policy or writer.

Retain the original BPLACE1 commands. Two real read-only RGB packet digests
use a fixture transport, not an LLM. Read both references after subscription
closure and a subsequent write. Physical data is evaluated only after exit.
"""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from rua_r06m.b_place import Caller, TASKS, OUT, trace
from rua_r06m.continuation import Single
from study import run
from .pull import PullReview


class Fixture(PullReview, Single):
    pass


def result(messages, i):
    msg, = [m for m in messages if m.get('tool_call_id') == 'fixture-'+str(i)]
    return json.loads(msg['content'])


def pixels(encoded):
    return np.asarray(Image.open(BytesIO(b64decode(encoded.split(',')[1], validate=True))))


def digest(wire):
    assert not wire['tools']
    return [sha256(pixels(p['image_url']['url']).tobytes()).hexdigest()
            for p in wire['messages'][-1]['content'] if p['type']=='image_url']


def reader(wire):
    hashes = digest(wire)
    assert len(hashes)==2
    return dict(profile=wire['profile'], synthetic='fixture RGB digests only', capacity=4096,
                usage=dict(prompt_tokens=5, completion_tokens=2, total_tokens=7),
                choices=[dict(finish_reason='stop', message=dict(role='assistant',
                    content='Diagnostic raw RGB SHA256 '+json.dumps(hashes)))])


class Main(Caller):
    def __call__(self, data):
        i = self.n
        packet = super().__call__(data)
        choice, = packet['choices']
        msg = choice['message']
        calls = msg.get('tool_calls') or []
        if i in (3,6) and calls:
            f = calls[0]['function']
            q = dict(reference=result(data['messages'],0)['reference'],
                     question='Return dual image digests for the developer transport control.')
            f['arguments'] = json.dumps(dict(json.loads(f['arguments']),during_motion=q))
        elif i in (9,10):
            key = result(data['messages'],{9:3,10:6}[i])['motion_review']['review_id']
            msg.update(content='',tool_calls=[dict(type='function', id=f'fixture-{i}',function=dict(
                name='read_motion_review',arguments=json.dumps(dict(review_id=key))))])
            choice['finish_reason'] = 'tool_calls'
        return packet


def main(old):
    driver = Main('openarm-g-native')
    policy = Fixture(task=TASKS[0],semantic_port=19152,review_client=reader)
    with policy.review_session(driver):
        root = run(OUT.name, model=driver, effort='low', limit=None, experiment=policy,
                   followup_tasks=TASKS[1:])
    (OUT/'run').write_text(root.name)
    def read(path):
        return json.loads(path.read_bytes())
    e = read(root/'events.json')
    print('terminal',root.name,e['termination'],driver.n, flush=True)
    records = {c['i']:c for c in e['calls']}
    print([(c['i'],c['tool'],c['schema'],c['result'].get('status')) for c in e['calls']],flush=True)
    (OUT/'trace.json').write_text(json.dumps(trace(root),indent=2))
    assert e['termination']=='stop' and driver.n==12
    comparison = {}
    with np.load(old/'physics.npz',allow_pickle=False) as prior, np.load(root/'physics.npz',allow_pickle=False) as now:
        for k in ('time','qpos','qvel','ctrl'):
            comparison[k] = [len(now[k]),len(prior[k]),bool(np.array_equal(now[k],prior[k]))]
    comparison['contacts'] = (old/'contacts.json').read_bytes()==(root/'contacts.json').read_bytes()
    (OUT/'comparison.json').write_text(json.dumps(comparison,indent=2))
    assert len(read(root/'operations.json'))==2
    views = []
    for index,turn in ((3,9),(6,10)):
        before = read(old/f'{index}.response.json')['choices'][0]['message']['tool_calls'][0]['function']
        current = read(root/f'{index}.response.json')['choices'][0]['message']['tool_calls'][0]['function']
        assert current['name']==before['name']
        a,b = [json.loads(f['arguments']) for f in (before,current)]
        b.pop('during_motion')
        for key in ('preview_id','snapshot_id'):
            if key in a:
                assert a.pop(key) and b.pop(key)
        assert a == b
        out = records[index]['result']
        ref = out['motion_review']
        folder = root/'motion-reviews'/ref['review_id']
        start = read(folder/'start.json')
        end = read(folder/'return.json')
        record = read(folder/'review.json')
        src = read(folder/'source.json')
        wire = read(folder/'request.json')
        assert ref['prefix_confirmed'] and ref['authorization'] is None
        assert out['attempt_id']==end['attempt'] and end['confirmed']
        hashes = []
        for cam in start['views']:
            path = root/'stream'/src['views'][cam]['file']
            assert 'sha256:'+sha256(path.read_bytes()).hexdigest()==src['views'][cam]['evidence']
            with np.load(path,allow_pickle=False) as z:
                assert json.loads(str(z['body']))==src['state']
                hashes.append(sha256(z['rgb'].tobytes()).hexdigest())
        assert hashes == digest(wire)
        actual = result(read(root/f'{turn+1}.request.json')['messages'],turn)
        assert actual==records[turn]['result']
        assert actual['authorization'] is actual['current_applicability'] is None
        assert actual['source_attempt']==out['attempt_id'] and actual['review_id']==ref['review_id']
        assert actual['same_task']==actual['same_operation_count']==(index==6)
        assert actual['review']['opinion']==record['text'] and not out.get('opinion')
        views.append(dict(operation=start['operation'], frame=src['state']['state_id'],
            sample=record['sample_s'], source_task=start['task'], rgb=hashes, ref=ref,
            attempt=end['attempt'], revisions=record['revisions'], returned_ns=end['returned_ns'],
            captured_ns=record['capture_ns'], sent_ns=record['send_ns'], ready_ns=record['ready_ns'],
            next_wire=turn+1,same_task=actual['same_task'], same_operation=actual['same_operation_count']))
    result_data = dict(run=root.name,prior=old.name,comparison=comparison,terminal=e['termination'],
        sim_s=e['sim_s'],wall_s=e['wall_s'],views=views,reads=e['motion_review_reads'],
        inference=0, scope='developer fixture with new simulated physics and actual pixels only')
    (OUT/'result.json').write_text(json.dumps(result_data,indent=2))
    print(comparison,flush=True)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    main(Path(sys.argv[1]))
