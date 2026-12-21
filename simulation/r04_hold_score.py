"""Post-answer only. Check raw archived commands and contact series, not policy text."""
import gzip
import json
import sys
import tempfile
from pathlib import Path

from r01_a11_score import assess, evidence, SIDE
from r03g_ledger import audit


def score(tag):
    d = Path("r03c_data") / tag
    meta = audit(tag, False)
    scene = json.loads((d/"config.json").read_bytes())["r03e_boxes"]
    from r04a_pair import PAIRS
    assert scene == {**{k:v[0] for k,v in PAIRS.items()},"R04S51":"R04A","R04S52":"R04B","R04S81":"R04B","R04S82":"R04B","R04S83":"R04B","R04S84":"R04B","R04S85":"R04B"}[tag]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        for name in ("boundary","a11"):
            (p/(name+".jsonl")).write_bytes(gzip.decompress((d/(name+".jsonl.gz")).read_bytes()))
        assert (p/"boundary.jsonl").read_bytes() == (d/"control/audit.jsonl").read_bytes()
        calls = list(map(json.loads, (p/"boundary.jsonl").read_bytes().splitlines()))
        if any(c['errors'] or c['error'] or c['receipt']['status'] != 'segment_finished' for c in calls):
            return dict(steps=meta['steps'], stop=calls[-1]['receipt']['status'], verified=None)
        (p/"trace.jsonl").symlink_to((d/"evaluation/trace.jsonl").resolve())
        rows = evidence(p,meta['steps'])
    rows = rows[next(i for i,r in enumerate(rows) if r['terminal']):]
    result = assess(rows,"19")
    t = rows[-1]['time']
    base = rows[0]['objects']['19']['xyz'][2]
    for row in reversed(rows):
        o = row['objects']['19']
        if (o['links'] or o['clearance'] <= result['tolerance'] or
            o['xyz'][2]-base <= .03 or
            {SIDE[g] for g,b,ok in row['fingers'] if b==19 and ok} != {0,1}):
            break
        t = row['time']
    return dict(result, steps=meta['steps'], last_cmd=calls[-1]['cmd'],
                contiguous_above_30mm_opposed_free_s=rows[-1]['time']-t)


if __name__ == '__main__':
    print(json.dumps({tag:score(tag) for tag in sys.argv[1:]},indent=2))
