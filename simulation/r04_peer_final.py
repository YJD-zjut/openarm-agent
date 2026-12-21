"""Independent final compact-record audit; never substitutes saved scores for physics."""
import base64
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def review(root, manifest):
    missing, verified = [], 0
    for line in (root / manifest).read_text().splitlines():
        digest, size, name = line.split('\t')
        p = root / name
        if not p.is_file():
            missing.append(name)
            continue
        raw = p.read_bytes()
        assert len(raw) == int(size) and hashlib.sha256(raw).hexdigest() == digest
        verified += 1
    runs = []
    for p in sorted((root / 'runs').iterdir()):
        read = lambda name: json.loads((p / (name + '.json')).read_bytes())
        events = read('events')
        calls, tokens, requests = {}, Counter(), []
        for f in sorted(p.glob('*.request.json'), key=lambda f: int(f.name.split('.')[0])):
            i = int(f.name.split('.')[0])
            request, response = read(f'{i}.request'), read(f'{i}.response')
            requests.append(i)
            tokens.update(response.get('usage') or {})
            for c in (response.get('choices') or [{}])[0].get('message', {}).get('tool_calls') or []:
                assert c['id'] not in calls
                calls[c['id']] = (i, c['function']['name'], json.loads(c['function']['arguments']))
        assert requests == list(range(len(events['requests'])))
        captures, rejects, unknown = [], [], []
        for c in events['calls']:
            i, name, args = calls[c['id']]
            assert i == c['i'] and name == c['tool']
            result = c['result']
            if name == 'get_robot_snapshot' and result.get('snapshot_id'):
                sid = result['snapshot_id']
                body = read(sid + '.body')['measurement']
                assert body['state_id'] == sid
                next_request = read(f'{i + 1}.request')
                delivered = [hashlib.sha256(base64.b64decode(z['image_url']['url'].split(',')[1])).hexdigest()
                             for z in next_request['messages'][-1]['content']
                             if z.get('type') == 'image_url']
                expected = [hashlib.sha256((p / (sid + camera + '.png')).read_bytes()).hexdigest()
                            for camera in ('d415', 'd435')]
                assert expected == delivered[-2:]
                captures.append(body['time_s'])
            if result.get('error') == 'operation_identity':
                assert result.get('dispatched') is False
                rejects.append(dict(turn=i, after_operation=args.get('after_operation'),
                                    sim_s=result.get('sim_time'),
                                    last_operation=result.get('last_operation_number')))
            if result.get('execution_unknown'):
                unknown.append(dict(turn=i, error=result.get('error')))
        runs.append(dict(run=p.name, requests=len(requests), tokens=dict(tokens),
                         tools=dict(Counter(c['tool'] for c in events['calls'])),
                         captures_s=captures, identity_rejections=rejects,
                         unknown=unknown, recorded_operations=len(read('operations')),
                         termination=events['termination'], wall_s=events['wall_s'],
                         declared_physical=read('layers')['physical'],
                         physics_available=(p / 'physics.npz').exists(),
                         independent_strict_score='not recomputed: physics.npz absent',
                         scope='request/call identities, hashes, snapshot times, PNG bytes in next model input and returned rejection evidence; not server-wire reconciliation or force reconstruction'))
    return dict(verified=verified, missing=missing, runs=runs)


if __name__ == '__main__':
    print(json.dumps(review(Path(sys.argv[1]), sys.argv[2]), indent=2, allow_nan=False))
