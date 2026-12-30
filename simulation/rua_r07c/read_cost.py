"""Post-run only. Separate attempted reads, rejected bundles and repeated bytes."""
import json
from collections import Counter
from pathlib import Path
import sys


def measure(root):
    events = list(map(json.loads, next(root.glob('?'*32 + '.jsonl')).read_text().splitlines()))
    assert events[-1]['kind'] == 'end' and not events[-1]['unknown']
    turns = {}
    grids = Counter()
    for x in events:
        if x['kind'] == 'preflight':
            t = x['turn']
            reply = json.loads((root/f'{t}.response').read_bytes())
            calls = reply['choices'][0]['message'].get('tool_calls') or []
            turns[t] = dict(names=[c['function']['name'] for c in calls],
                            tokens=reply['usage']['total_tokens'], rejects=[])
        if x['kind'] == 'receipt':
            result = x['result']
            out = result.get('output')
            if isinstance(out,dict) and out.get('error') == 'unsafe concurrent actions':
                assert result['status']=='not_started' and not result['components']
                turns[t]['rejects'].append(x['call_id'])
        if x['kind'] == 'gallery_prepared':
            grids[x['grid']['image_sha256']] += 1
    rejects = {i:v for i,v in turns.items() if v['rejects']}
    for i,v in rejects.items():
        assert len(v['names'])==len(v['rejects'])
    compatible = {i:v for i,v in rejects.items() if v['names'].count('sensor_history')==1
                  and not set(v['names'])-{'sensor_history','query_memory','experience','read_body_state'}}
    return dict(rejects=rejects, archive_text_candidates=list(compatible),
                attempt_tokens=sum(v['tokens'] for v in compatible.values()),
                gallery_prepared=sum(grids.values()), unique_gallery_bytes=len(grids),
                caveat='Attempt cost, not avoidable tokens. Same image may be needed again after eviction.')


if __name__ == '__main__':
    print(json.dumps(measure(Path(sys.argv[1])), indent=2))
