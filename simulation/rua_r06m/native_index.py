"""OpenArm native terminal runs. A tool call is not a physical dispatch."""
import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path

from rua_r05m.native_experience_source import delivered
from rua_r05m.session_binding import check_identity, fingerprint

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


def unresolved(root, job, turn, cid, feedback):
    """Prove local inclusion + server acceptance only. Never infer completion."""
    name = str(turn+1)
    packet = json.loads((root/(name+'.response.json')).read_bytes())
    rid = packet['client_request_id']
    if (packet.get('delivery'), packet.get('error')) != ('unknown', 'delivery_unknown') or not (
            len(rid) == 32 and all(x in '0123456789abcdef' for x in rid)):
        raise ValueError('not a terminal transport unknown')
    wire = json.loads((root/(name+'.request.json')).read_bytes())
    raw = (job/'requests'/(rid+'.jsonl')).read_bytes()
    events = [json.loads(s) for s in raw.splitlines()]
    post, = [e for e in events if e['event'] == 'post_intent']
    accepted, = [e for e in events if e['event'] == 'accepted']
    if (any(e['request_id'] != rid or e['event']=='transport_response' for e in events)
            or post['run_id'] != 'R05M-'+job.name or events[-1]['event'] != 'unresolved'
            or fingerprint(dict(wire,client_request_id=rid)) != post['payload_fingerprint']):
        raise ValueError('ambiguous terminal request')
    check_identity(accepted['identity'],rid,post['run_id'],post['endpoint'])
    echo, = [m for m in wire['messages'] if m['role']=='tool' and m['tool_call_id']==cid]
    if json.loads(echo['content']) != feedback:
        raise ValueError('local echo mismatch')
    return dict(client_request_id=rid, journal_sha256=sha256(raw).hexdigest(),
                payload_fingerprint=post['payload_fingerprint'])


def index(root, job):
    def read(name):
        return json.loads((root/name).read_bytes())

    episode = read('events.json')
    windows = None
    if (root/'instructions.json').is_file() or 'research_followups' in episode:
        from .goal_windows import trace
        windows = trace(root)
    operations = unique(read('operations.json'), 'attempt_id')
    unique(episode['calls'], 'id')
    model_calls = []
    for path in sorted(root.glob('*.response.json'),key=lambda p:int(p.name.split('.')[0])):
        packet = read(path.name)
        if packet.get('delivery') == 'reply_received':
            model_calls.extend((int(path.name.split('.')[0]),x['id'],x['function']['name'])
                               for x in packet['choices'][0]['message'].get('tool_calls') or [])
    if model_calls != [(c['i'],c['id'],c['tool']) for c in episode['calls']]:
        raise ValueError('model versus episode inventory mismatch')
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
        if windows is not None:
            row['request_goal'] = windows['turns'][t]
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
                    t != episode['calls'][-1]['i']):
                raise
            row.update(unresolved=unresolved(root, job, t, cid, feedback), delivery='unverified_next_response', exchange_sha256=None)
        else:
            row.update(delivery='paired', exchange_sha256=digest(exchange),
                       offered=exchange['tool_was_offered'], files=evidence['source_hashes'],
                       journals=evidence['journal_hashes'])
        rows.append(row)
    if seen != set(operations):
        raise ValueError('orphan operation')
    record = dict(run=root.name, body='OpenArm.native.sim', termination=episode['termination'],
                task_sha256=digest(task), operations_sha256=sha256((root/'operations.json').read_bytes()).hexdigest(),
                counts=Counter(r['delivery'] for r in rows), rows=rows)
    if windows is not None:
        record['instruction_windows'] = windows
    return record


if __name__ == '__main__':
    out = Path(os.environ['R04_OUTPUT'])
    for name, run in RUNS.items():
        data = index(Path.home()/'evorua-r06-i03-fixed/simulation/runs'/run,out.parent/('M05-R06'+name))
        print(name, data['counts'], Counter((r['operation']['status'],len(r['operation']['stages']))
                                          for r in data['rows'] if r['operation']),flush=True)
        (out/(name+'.json')).write_text(json.dumps(data, indent=2, allow_nan=False))
