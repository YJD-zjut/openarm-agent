"""Replay S026 recorded contact facts, not physical integration or authorization."""
import copy
import hashlib
import json
from pathlib import Path

from r01_a11_guard import Track

root = Path('runs/e805fa5ccd6443718a91c32fd80df1d6')
path = root / 'evaluation/a11.jsonl'
rows = [json.loads(s) for s in path.read_text().splitlines()]
track = Track()
prior = None
for row in rows:
    x = copy.deepcopy(row)
    x['objects'] = {int(k): v for k, v in x['objects'].items()}
    before = copy.deepcopy(track)
    error = track.update(x, x['action'], False)
    if error:
        assert error == row['error'] == 'unexpected contact'
        assert x['fingers'] == [[16, 19, True]]
        assert x['action'] == 'move'
        assert prior is not None and not prior['fingers']
        close = copy.deepcopy(before)
        assert close.update(x, 'close', False) is None
        assert close.body == 19 and not close.facts['opposed_recent']
        # Action-label substitution isolates a policy dependency, NOT an
        # executed close or evidence this approach is safe to continue.
        outside = copy.deepcopy(x)
        outside['fingers'][0][2] = False
        assert copy.deepcopy(before).update(outside, 'close', False) == 'outside contact scope'
        multi = copy.deepcopy(x)
        multi['fingers'].append([14, 21, True])
        assert copy.deepcopy(before).update(multi, 'close', False) == 'multiple bodies'
        result = dict(
            source=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            first_error=dict(time=x['time'], index=x['index'], action=x['action'],
                fingers=x['fingers'], error=error, object=x['objects'][19],
                tcp=x['tcp'], pads=x['pads'],
                pairs=[p for p in x['pairs'] if 19 in p[2:4]]),
            prior=dict(time=prior['time'], index=prior['index'], tcp=prior['tcp']),
            action_only_counterfactual=dict(action='close', error=None, facts=close.facts),
            controls=['original move rejected', 'same recorded facts close accepted',
                      'out-of-scope rejected', 'multiple objects rejected'],
            scope='Recorded facts / current Track only. No integration, model generation, safety waiver or new online permission.',
        )
        print(json.dumps(result, indent=2, allow_nan=False))
        break
    prior = x
else:
    raise AssertionError('Expected original failure absent')
