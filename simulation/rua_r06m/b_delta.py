"""Offline B04. Compare delivered rows with two lossy counterfactual projections."""
import hashlib
from rua_r05m.session_binding import fingerprint
import json
import os
from pathlib import Path

out = Path(os.environ['R04_OUTPUT'])
run = 'aa07a2fa5283444f83fe42083330c817'
root = Path('runs') / run
hashes = {}


def data(p):
    b = p.read_bytes()
    hashes[p.name] = hashlib.sha256(b).hexdigest()
    return b


def size(rows):
    return len(json.dumps(rows, separators=(',', ':'), ensure_ascii=False).encode())


def project(previous, chunk, received):
    if not received:
        return previous
    candidate = previous.copy()
    for row in chunk:
        i = row['cursor']
        if i in candidate:
            assert candidate[i] == row
        else:
            assert i == len(candidate) + 1
            candidate[i] = row
    return candidate


frames = list(map(json.loads, data(root/'stream.jsonl').splitlines()))
assert len(frames) == 70 and all(f['run'] == run and f['revision'] == i
                                 for i, f in enumerate(frames, 1))
pairs = []
for a, b in zip(frames[::2], frames[1::2], strict=True):
    for k in ('reference', 'state_id', 'time_s', 'contacts', 'tcp_m', 'body_id'):
        assert a[k] == b[k]
    assert (a['camera'], b['camera']) == ('d415', 'd435')
    pairs.append(b['captured_ns'] - a['captured_ns'])
assert min(pairs) > 0
goals = json.loads(data(root/'instructions.json'))['user_sha256']
assert len(set(goals)) == 2
history = {}
windows = []
for g, turn in enumerate((6, 13)):
    request = json.loads(data(root/f'{turn}.request.json'))
    msgs = request['messages']
    assert [fingerprint(m['content']) for m in msgs
            if m['role'] == 'user' and isinstance(m['content'], str)] == goals[:g+1]
    call, = json.loads(data(root/f'{turn-1}.response.json'))['choices'][0]['message']['tool_calls']
    arg = json.loads(call['function']['arguments'])
    msg, = [m for m in msgs if m.get('tool_call_id') == call['id']]
    ret = json.loads(msg['content'])
    if not g:
        watch = ret['watch_id']
        rows = list(map(json.loads, data(root/(watch+'.context.jsonl')).splitlines()))
    assert watch == ret['watch_id'] == arg['watch_id']
    ctx = ret['motion_context']
    assert ctx['action_authorization'] is None and not ctx['error']
    assert len(history) == arg['motion_after']
    chunk = ctx['rows']
    assert project(history, chunk, False) == history
    history = project(history, chunk, True)
    assert list(history.values()) == rows[:ctx['cursor']]
    windows.append(dict(goal=goals[g], turn=turn, region=ret['cursor'], motion=len(history),
                        added=len(chunk), full_bytes=size(rows[:len(history)]), delta_bytes=size(chunk)))
assert list(history.values()) == rows
assert project(history, rows[:17], True) == history
assert not rows[windows[0]['region']:] and rows[windows[0]['motion']:] == [rows[-1]]
crossing = []
for r in rows:
    src = r['source']
    a, b = [frames[j-1] for j in (src['revision'], r['basis_revision'])]
    assert a['camera'] == b['camera'] == src['camera'] == 'd415'
    assert a['reference'] == b['reference'] == src['reference'] == ret['reference']
    assert a['state_id'] == r['capture_state'] and b['state_id'] == r['basis_state']
    assert a['published_ns'] <= b['published_ns'] <= r['as_of_ns']
    assert r['sampled_contacts'] == b['contacts'] and r['held'] is r['current_pose'] is None
    if a['contacts'] != b['contacts']:
        crossing.append([r['cursor'], src['revision'], r['basis_revision']])
assert crossing
ledger = Path.home()/'evorua-management/research/r06_monitor/E04/client/lifecycle.json'
unknown, = [r for r in json.loads(data(ledger))['requests'] if r['status'] == 'unknown']
assert unknown['request_id'] == 'b6ecd8ec01474565b7c145dd7dfcb75f'
assert unknown['events']['transport_response'] == 0
result = dict(run=run, windows=windows, contact_crossings=crossing, distinct_clock_pairs=len(pairs),
              min_gap_ns=min(pairs), max_gap_ns=max(pairs), lost_if_one_cursor=[18],
              second_delivery_source_basis=[rows[-1]['source']['revision'], rows[-1]['basis_revision']],
              historical_only=True, unresolved_other_run=unknown, sha256=hashes)
(out/'result.json').write_text(json.dumps(result, indent=2))
print(windows, crossing)
