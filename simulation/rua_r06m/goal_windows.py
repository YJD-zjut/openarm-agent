"""Offline task identities in actual OpenArm model inputs, never a task controller."""
import json
from pathlib import Path

from rua_r05m.session_binding import fingerprint


def trace(root):
    root = Path(root)
    def read(name):
        return json.loads((root/name).read_bytes())

    events = read('events.json')
    expected = read('instructions.json')
    joins = events.get('research_followups', [])
    if expected['run_id'] != root.name or expected['config_sha256'] != fingerprint(read('config.json')):
        raise ValueError('configuration identity')
    if not expected.get('user_sha256') or len(expected['user_sha256'])<2:
        raise ValueError('incomplete instruction registration')
    if len(joins) >= len(expected['user_sha256']):
        raise ValueError('unregistered followup')
    after = {b['after_turn']:b for b in joins}
    requests = len(events['requests'])
    if (len(after) != len(joins) or list(after) != sorted(after)
            or any(type(t)!=int or not 0<=t<requests-1 for t in after)
            or {p.name for p in root.glob('*.followup.json')} != {f'{t}.followup.json' for t in after}
            or {p.name for p in root.glob('*.request.json')} != {f'{t}.request.json' for t in range(requests)}):
        raise ValueError('boundary inventory')
    operations = read('operations.json')
    attempt_turn = {}
    for c in events['calls']:
        key=c['result'].get('attempt_id')
        if not key:
            continue
        if key in attempt_turn:
            raise ValueError('duplicate operation reference')
        attempt_turn[key]=c['i']
    if len(attempt_turn)!=len(operations) or set(attempt_turn)!={a['attempt_id'] for a in operations}:
        raise ValueError('operation references')
    active = 0
    turns = []
    op = 0
    previous_s = 0
    for i in range(requests):
        wire = read(f'{i}.request.json')
        msgs = wire['messages']
        text = [m['content'] for m in msgs if m['role']=='user' and isinstance(m['content'], str)]
        if [fingerprint(t) for t in text] != expected['user_sha256'][:active+1]:
            raise ValueError('wrong instructions in actual input')
        turns.append(dict(turn=i, goal=active, task_sha256=fingerprint(text[-1])))
        if i not in after:
            continue
        b = after[i]
        if (b != read(f'{i}.followup.json') or b['run_id'] != root.name or
                type(b['operation_number']) is not int or not op<=b['operation_number']<=len(operations)
                or not previous_s<=b['sim_s']<=events['sim_s']):
            raise ValueError('boundary state')
        op, previous_s = b['operation_number'], b['sim_s']
        if sum(turn<i for turn in attempt_turn.values())!=op or any(turn==i for turn in attempt_turn.values()):
            raise ValueError('unexpected action at user boundary')
        if (op and operations[op-1]['actual_after']['sim_time']>previous_s or
                op<len(operations) and operations[op]['actual_before']['sim_time']<previous_s):
            raise ValueError('operation outside boundary')
        packet = read(f'{i}.response.json')
        choice, = packet['choices']
        msg = choice['message']
        if (packet.get('error') or choice['finish_reason']!='stop' or msg['role']!='assistant'
                or msg.get('tool_calls') not in (None,[]) or msg.get('function_call')
                or not isinstance(msg.get('content'),str) or not msg['content'].strip()):
            raise ValueError('not an answer')
        successor = read(f'{i+1}.request.json')['messages']
        if successor != msgs+[msg,dict(role='user',content=b['task'])]:
            raise ValueError('history or successor mismatch')
        active += 1
    return dict(run=root.name, input_goals=active+1 if requests else 0,
                registered=len(expected['user_sha256']), turns=turns, boundaries=joins,
                scope='local model inputs only; service delivery, physics and correctness separate')
