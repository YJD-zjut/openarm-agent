"""Compare raw withdrawal witnesses against S028, without simulation/replay."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys


def main(evidence):
    base = Path(evidence)

    def load(tag, run):
        p = base / tag / 'raw' / run
        events = [json.loads(s) for s in next(p.glob('?' * 32 + '.jsonl')).read_text().splitlines()]
        audits = [json.loads(s) for s in (p / 'control/audit.jsonl').read_text().splitlines()]
        contacts = [json.loads(s) for s in (p / 'evaluation/a11.jsonl').read_text().splitlines()]
        return p, events, audits, contacts

    orig = load('I01-E31', '55dcfd803a3c432dbf9a158cd9d343e1')
    d151 = load('I01-E34', '001a2967cb0e432cb7db77fdb7dd3497')
    d152 = load('I01-E33', '3d09c66554a343908e0f0dc0931c98c2')
    dispatches = lambda item: [e['cmd'] for e in item[1] if e['kind'] == 'dispatch']
    old, straight, via = map(dispatches, (orig, d151, d152))
    assert len(old) == len(straight) == 19 and len(via) == 20
    assert old == straight and old[:18] == via[:18]
    assert old[-1] == via[-1]
    proposed, = json.loads((orig[0] / '63.response').read_bytes())['choices']
    call, = proposed['message']['tool_calls']
    assert call['function']['name'] == 'preview_move'
    args = json.loads(call['function']['arguments'])
    assert args['frame'] == 'world' and args['xyz_m'] == via[-2]['xyz']
    assert via[-2]['quat'] == old[-1]['quat']
    traces = [(item[0] / 'evaluation/trace.jsonl').read_bytes() for item in (d151, d152)]
    lines = [raw.splitlines(keepends=True) for raw in traces]
    assert list(map(len, lines)) == [304, 327]
    assert lines[0][:300] == lines[1][:300]
    manifest = {line[66:]: line[:64] for line in (base / 'I01-E31/originals.sha256').read_text().splitlines()}
    original_trace_hash = manifest[orig[0].name + '/evaluation/trace.jsonl']
    assert hashlib.sha256(traces[0]).hexdigest() == original_trace_hash
    assert d151[2][-1]['receipt']['steps'] == 4
    assert d151[2][-1]['receipt']['status'] == 'unknown'
    assert d151[2][-1]['receipt']['first']['sample'] == [4, 3]
    assert d151[1][-1]['unknown'] and d151[1][-1]['locked']
    assert [a['receipt']['steps'] for a in d152[2][-2:]] == [17, 10]
    assert all(a['receipt']['status'] == 'segment_finished' for a in d152[2][-2:])
    assert not d152[1][-1]['unknown'] and not d152[1][-1]['locked']
    rows = []
    for label, item in (('D151', d151), ('D152', d152)):
        tail_audits = item[2][-1:] if label == 'D151' else item[2][-2:]
        keys = {a['receipt']['execution'] for a in tail_audits}
        tail = [c for c in item[3] if c['key'][0] in keys]
        assert tail
        first, last = tail[0], tail[-1]
        distance = lambda a, b: math.sqrt(sum((x-y)**2 for x, y in zip(a, b)))
        hits = [c for c in tail if c['fingers']]
        if label == 'D152':
            assert not hits
        else:
            assert hits and any(set(pair[2:4]) == {16, 21} for pair in hits[0]['pairs'])
        rows.append(dict(branch=label, steps=sum(a['receipt']['steps'] for a in item[2]),
                         preintegrations=sum(a['scans'] for a in item[2]),
                         tail_finger_records=len(hits),
                         tcp_net_retreat_m=distance(first['tcp'], last['tcp']),
                         blue_net_displacement_m=distance(first['objects']['21']['xyz'], last['objects']['21']['xyz']),
                         final_blue_links=last['objects']['21']['links'],
                         final_blue_clearance=last['objects']['21']['clearance'],
                         final_receipt=tail_audits[-1]['receipt'], end=item[1][-1]))
    assert [r['steps'] for r in rows] == [304, 327]
    result = dict(contributor='Monitor', fixed='c5b041fd', branches=rows,
                  original18commands_identical=True, prefix300trace_bytes_identical=True,
                  D151_fulltrace_matches_original_manifest_sha256=original_trace_hash,
                  via_target_is_original63_preview_request=True, model_calls=0, physics_steps=0,
                  scope='Independent raw ledger/control/contact/trace comparison, not peer checker or new simulation. '
                  'Original trace hash verified via original manifest because original trace bytes were not in E31. '
                  'Developer-selected route is not autonomous recovery, learning benefit, universal safe route or '
                  'proof every incidental contact is dangerous. Source63 proposed preview is not executed original motion. '
                  'No original unknown replay or task-score change.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(result, indent=2))
    print('original commands/full trace hash and common prefix verified; guarded route counterfactual distinguished')


if __name__ == '__main__':
    main(sys.argv[1])
