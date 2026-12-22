"""Offline S002 scoped history. Only the four actual model-visible tool exchanges.

Generate before a new trial, never from the online environment or evaluator.
The prepared journal is a private copy per run. No effect unless queried.
"""
from hashlib import sha256
import json
from pathlib import Path
from rua_r05.assets import Assets

SOURCE = '29c31542b3204b29a7b98e5ce4192172'


def exchanges(folder):
    inventory = json.loads((Path(__file__).parent/'results/S002-inventory.json').read_text())
    if folder.name != inventory['raw_run'] or folder.name != SOURCE:
        raise ValueError('wrong source')
    hashes = {r['path']:r['sha256'] for r in inventory['files']}
    records = []
    for i in range(20,24):
        path = folder/f'{i}.wire'
        data = path.read_bytes()
        if sha256(data).hexdigest() != hashes[path.name]:
            raise ValueError('source digest mismatch')
        messages = json.loads(data)['messages']
        reply = next(m for m in reversed(messages) if m['role']=='tool')
        call, = next(m for m in reversed(messages) if m['role']=='assistant')['tool_calls']
        if reply['tool_call_id'] != call['id']:
            raise ValueError('unbound feedback')
        records.append((call['function']['name'], json.loads(call['function']['arguments']),
                        json.loads(reply['content']), hashes[path.name]))
    return records


def extract(records):
    if [r[0] for r in records] != ['execute_plan','preview_move','observe','preview_move']:
        raise ValueError('unexpected tools')
    motion, denied, obs, preview = (r[2] for r in records)
    if not (motion['status']=='motion_completed' and motion['prior_snapshot']=='historical'
            and denied==dict(status='not_started',reason='observe for current depth')
            and obs['status']==preview['status']=='read'
            and motion['body']['id']==obs['body']['id']==preview['state']
            and preview['snapshot']==obs['snapshot_id']
            and records[1][1]==records[3][1]==preview['args']):
        raise ValueError('unmatched preview, snapshot or body')
    return [
        dict(tool='execute_plan',status=motion['status'],prior_snapshot=motion['prior_snapshot']),
        dict(tool='preview_move',**denied),
        dict(tool='observe',status=obs['status']),
        dict(tool='preview_move',status=preview['status'],same_arguments=True,
             observed_state_matches=True)]


def prepare(folder, path, kind):
    if kind not in ('empty','raw','conditional'):
        raise ValueError('unknown treatment')
    records = exchanges(folder)
    content = dict(excerpt=extract(records))
    conditions = dict(body='Panda',tool='preview_move')
    if kind=='conditional':
        conditions.update(prior_snapshot='historical')
        content['scope'] = ('This Panda preview checks current depth and matching body state. '
                            'The same preview arguments were readable after a matching observation. '
                            'This says nothing about path safety, grasp success or other tools.')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.touch(exist_ok=False)
    if kind!='empty':
        Assets(path).put('preview-depth',dict(content=content, conditions=conditions,
            kind='conditional candidate' if kind=='conditional' else 'historical excerpt',
            verification='source checked by Scientist; no independent adoption'),
            dict(run=SOURCE, source='autonomous Panda; developer selected excerpt',
                 interpretation='Scientist' if kind=='conditional' else None,
                 wire_sha256=[r[3] for r in records]))
    return sha256(path.read_bytes()).hexdigest()
