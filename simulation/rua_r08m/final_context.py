"""Post hoc. Match execution IDs inside the actual terminal model projection."""
from pathlib import Path
import json
import sys
from rua_r07bm.cross import ledger, save, sha


def review(root, first):
    run, raw, manifest, reg, ev, events = ledger(root.name, root)
    checked = json.loads(first.read_bytes())
    assert checked['manifest'] == manifest and checked['run'] == run
    n = checked['cost']['requests']
    b = raw[f'{n}.wire']
    assert sha(b) == ev['delivery'][-1]['wire'] and ev['delivery'][-1]['accepted_response']
    refs = []
    for i, msg in enumerate(json.loads(b)['messages']):
        c = msg.get('content')
        if not isinstance(c, str) or not c.startswith('Historical references '):
            continue
        for item in json.loads(c[c.index('[{'):]):
            if 'execution' in item:
                refs.append((i, item))
    results = []
    for op in checked['segments']:
        matching = [(i,v) for i,v in refs if v['execution'] == op['execution']]
        for i, item in matching:
            result = item.get('historical_boundary_only', {})
            if result:
                assert result['step'] == op['end_step']
            results.append(dict(turn=op['turn'], message=i, projection=item, final_opposed=op['opposed_end']))
    print('matched historical executions',len(results),'of',len(checked['segments']))
    save(root.name+'-context.json',dict(run=run,wire_sha=sha(b),turn=n,entries=results))


if __name__ == '__main__':
    review(Path(sys.argv[1]), Path(sys.argv[2]))
