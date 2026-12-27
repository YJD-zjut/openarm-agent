"""Independent projections of the three frozen A ledgers, never re-submit them."""
from base64 import b64decode
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rua_r07m.panda import read_subset
from .addresses import ArchiveAddresses, project


def canonical(w):
    return json.dumps(w, separators=(',', ':'), allow_nan=False).encode()


def sha(b):
    return sha256(b).hexdigest()


def dirs(w):
    return [(i, json.loads(m['content'])['historical_addresses'])
            for i, m in enumerate(w['messages']) if m.get('role') == 'tool'
            and 'historical_addresses' in str(m.get('content'))]


def readcheck(data, run, w, views):
    from rua_r05 import sensors
    import r04_event
    # Offline transport. Preserve the recorded remote capture clock and explicitly
    # leave the arrival clock unknown. No local monotonic comparison is possible.
    s = object.__new__(sensors.SensorSession)
    s.source = 'offline diagnostic'
    s.diagnostic = dict(receipt={'execution': 'original/isolated'})
    s.seen = set()
    s.event = Mock()
    s.feedback = lambda cid, r: r
    s.unknown = True
    s.log = SimpleNamespace(inflight=False, obs=None, locked=True)
    s.history = list(w['messages'])
    # Restore the known absolute indices from the uncompressed C wire. Reject if
    # the logged historical prefix is absent or the two-image structure changed.
    for i in views:
        m = s.history[i]
        content = list(m['content'])
        prefix = 'Historical capture, not current. '
        assert content[0]['text'].startswith(prefix)
        content[0] = dict(content[0], text=content[0]['text'][len(prefix):])
        s.history[i] = dict(m, content=content)
        assert s.camera_pair(s.history[i])
    outputs = {}
    def get(name, **args):
        key = name + str(args)
        s.extra = None
        reply = s.actor(key, name, args)
        photos = [sha(b64decode(z['image_url']['url'].split(',')[1], validate=True))
                  for z in s.extra['content'] if z['type'] == 'image_url'] if s.extra else []
        outputs[key] = dict(status=reply['status'], png=photos,
                            evidence=reply.get('source', {}).get('evidence'))
        assert s.log.locked and s.log.obs is None and not s.log.inflight and s.unknown
        return reply, photos
    with tempfile.TemporaryDirectory() as d, patch.object(sensors, 'read_live', r04_event.tap):
        root = Path(d)/run
        root.mkdir()
        s.arm = SimpleNamespace(run=root)
        for k, raw in data.items():
            if re.fullmatch(run+'/r05-frame-[0-9]+.npz', k):
                (root/Path(k).name).write_bytes(raw)
        listing = get('sensor_history')[0]['steps']
        assert listing == list(range(15, 61, 5))
        for bad in [60, 63]:
            assert get('past_view', index=bad)[0]['status'] == 'not_started'
        assert get('sensor_history', step=63)[0]['status'] == 'not_started'
        sensor, p = get('sensor_history', step=60)
        assert not sensor['action_snapshot'] and sensor['source']['received_ns'] is None
        snap, q = get('past_view', index=32)
        assert snap['historical'] and len(q) == 2
        assert len(p) == 2 and p == q
        # Structural overlap counterexample. Same integer, different sources.
        s.history[15] = s.history[32]
        assert get('past_view', index=15)[1] == q
        assert get('sensor_history', step=15)[1] != q
    return dict(outcomes=outputs, synthetic_collision_at=15, execution='untouched',
                clock='offline tap, remote capture preserved, arrival unmeasured')


def controls(w, views):
    # A user posting a purported reference, a decimated tool set, a broken ID,
    # malformed steps or an already-compacted turn must not create new rights.
    tail = w['messages'][-1]
    def modified(*ms):
        return dict(w, messages=[*w['messages'][:-1], *ms])
    wrong = [modified(dict(tail, role='user')), modified(dict(tail, tool_call_id='X')),
             modified(tail,tail), dict(w, tools=[]),
             dict(w, messages=[w['messages'][0], tail])]
    for bad in [[True], [-1], [60,60], [63,60], ['60']]:
        v = dict(json.loads(tail['content']), steps=bad)
        wrong.append(modified(dict(tail, content=json.dumps(v))))
    for candidate in wrong:
        assert project(candidate, views) is candidate
    assert project(w, [True]) is w
    collision = dirs(project(w,[2,15,21,32]))[0][1]
    assert 15 in collision['sensor_history']['step'] and 15 in collision['past_view']['index']
    class Base:
        def prepare_context(self, payload, spent):
            return payload
    class Test(ArchiveAddresses, Base):
        history = list(range(33))
        event = Mock()
        def camera_pair(self, i):
            return i in views
    # Not an actual token count. Only verify the optional size fallback.
    with patch('r01_v2_count.count', side_effect=[10000, 30000]):
        full = Test().prepare_context(w, 0)
        assert full['max_tokens'] == 22760 and dirs(full)
        assert Test().prepare_context(w, 0) is w
    return dict(no_change=len(wrong)+1, capacity='synthetic fallback only')


def main():
    root = Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources'
    out = Path(os.environ['R04_OUTPUT'])
    old = Path.cwd()
    try:
        os.chdir(root/'R01/a0')
        from rua_r05 import sensors
        import r04b_window
    finally:
        os.chdir(old)
    report = {}
    for name in ['R07S001','R07S002','R07S003']:
        run, data, meta = read_subset(root/name)
        ledger, = [v for k, v in data.items() if re.fullmatch(run+'/.{32}\\.jsonl', k)]
        history = {}
        for row in map(json.loads, ledger.splitlines()):
            if row['kind'] == 'references':
                views = row['views']
            if row['kind'] == 'preflight':
                history[row['turn']] = views
        changed = []
        for i, ids in history.items():
            raw = data[run+'/'+str(i)+'.wire']
            w = json.loads(raw)
            prior = sha(canonical(w))
            v = project(w, ids)
            assert prior == sha(canonical(w))
            assert project(v, ids) is v
            if v is w:
                continue
            delta = dirs(v)
            assert v['tools'] is w['tools'] and len(delta) == 1
            pos, address = delta[0]
            assert pos == len(w['messages'])-1
            assert v['messages'][:pos] == w['messages'][:pos]
            restored = json.loads(v['messages'][pos]['content'])
            del restored['historical_addresses']
            assert restored == json.loads(w['messages'][pos]['content'])
            changed.append(dict(turn=i, views=ids, position=pos, orig=sha(raw),
                projected_compact_json=sha(canonical(v)), lookup=address,
                delta_bytes=len(canonical(v))-len(canonical(w))))
            if i == 14:
                report['controls'] = controls(w, ids)
                report['reads'] = readcheck(data, run, w, ids)
        print(name, len(history), 'affected', [z['turn'] for z in changed], flush=True)
        assert [z['turn'] for z in changed] == ([14,15,16] if name=='R07S003' else [])
        report[name] = dict(source=meta['subset_sha256'],run=run,
                            main_requests=len(history), changed=changed)
    (out/'addresses.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
