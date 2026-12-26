"""OpenArm native terminal runs. A tool call is not a physical dispatch."""
import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path

from rua_r05m.native_experience_source import delivered

RUNS = {'E02':'4b69ab9d76ba4cbb9b5672a0d606037c',
        'E03':'f92d944442eb458d8bfcbb26a58e641e',
        'E04':'50196b19cf954b949147f46382f3b97b'}


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def unique(rows, key):
    result = {}
    for row in rows:
        k = row[key]
        if not k or k in result:
            raise ValueError('ambiguous '+key)
        result[k] = row
    return result


def index(root, job):
    def read(name):
        return json.loads((root/name).read_bytes())

    episode = read('events.json')
    operations = unique(read('operations.json'), 'attempt_id')
    unique(episode['calls'], 'id')
    seen = set()
    rows = []
    task = read('0.request.json')['messages'][1]
    if task['role'] != 'user':
        raise ValueError('missing task')
    for c in episode['calls']:
        t, cid = c['i'], c['id']
        wire = read(f'{t}.request.json')
        if wire['messages'][1] != task:
            raise ValueError('task changed')
        row = dict(turn=t, call_id=cid, tool=c['tool'], decision=None, operation=None,
                   physical_effect=None, applicability=None, supervision=None)
        feedback = c['result']
        attempt = feedback.get('attempt_id') if isinstance(feedback, dict) else None
        if attempt:
            op = operations[attempt]
            if attempt in seen or any(op[k] != feedback[k] for k in ('operation_number','status')) or op['tool'] != c['tool']:
                raise ValueError('operation mismatch')
            seen.add(attempt)
            row['operation'] = {k:op[k] for k in ('attempt_id','operation_number','status','stages')}
        try:
            exchange, _, evidence = delivered(root,t,cid,job/'requests','R05M-'+job.name)
        except ValueError as error:
            if (episode['termination'] != 'delivery_unknown' or
                    str(error) != 'complete received native response required' or
                    read(f'{t}.response.json').get('delivery') != 'reply_received' or
                    read(f'{t+1}.response.json').get('delivery') != 'delivery_unknown'):
                raise
            row.update(delivery='unverified_next_response', exchange_sha256=None)
        else:
            row.update(delivery='paired', exchange_sha256=digest(exchange),
                       offered=exchange['tool_was_offered'], files=evidence['source_hashes'],
                       journals=evidence['journal_hashes'])
        rows.append(row)
    if seen != set(operations):
        raise ValueError('orphan operation')
    return dict(run=root.name, body='OpenArm.native.sim', termination=episode['termination'],
                task_sha256=digest(task), operations_sha256=sha256((root/'operations.json').read_bytes()).hexdigest(),
                counts=Counter(r['delivery'] for r in rows), rows=rows)


if __name__ == '__main__':
    out = Path(os.environ['R04_OUTPUT'])
    for name, run in RUNS.items():
        data = index(Path.home()/'evorua-r06-i03-fixed/simulation/runs'/run,out.parent/('M05-R06'+name))
        print(name, data['counts'], Counter((r['operation']['status'],len(r['operation']['stages']))
                                          for r in data['rows'] if r['operation']),flush=True)
        (out/(name+'.json')).write_text(json.dumps(data, indent=2, allow_nan=False))
