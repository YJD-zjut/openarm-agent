"""Count developer outputs, not raw observations or a new IK solve."""
from pathlib import Path
import collections,hashlib,json,os,sys


def summarize(seq):
    distinct=collections.defaultdict(list)
    state=set()
    flags=[]
    for r in seq:
        g=r['goal']
        key=tuple(g['xyz']+g['quat'])
        state.add(r['state'])
        passed=[]
        for v in (r['current'],r['initial']):
            ok=0<=v['mm']<=1 and 0<=v['rad']<=.01
            assert ok==v['meets_existing_resolution']
            passed.append(ok)
        distinct[key].append(passed)
        flags.append(passed)
    return dict(n=len(seq),states=len(state),distinct_targets=len(distinct),
        row_pass={k:sum(v[j] for v in flags) for j,k in enumerate(('current','initial'))},
        any_pass_per_target={k:sum(any(v[j] for v in tests) for tests in distinct.values())
                             for j,k in enumerate(('current','initial'))},
        both_missing=[r['ref'] for r,f in zip(seq,flags) if not any(f)])


if __name__=='__main__':
    raw=Path(sys.argv[1]).read_bytes()
    d=json.loads(raw)
    assert d['last_event'].endswith('/2691')
    answer=dict(input_sha256=hashlib.sha256(raw).hexdigest(),last_event=d['last_event'],
                through_turn32=summarize([r for r in d['rows'] if r['turn']<=32]),
                after_turn32=summarize([r for r in d['rows'] if r['turn']>32]),
                scope='Recount of released 95ba06c5 prefix outputs only. Raw qpos, targets, joint interpolation, clearance and controller effects not established.')
    (Path(os.environ['R04_OUTPUT'])/'prefix.json').write_text(json.dumps(answer,indent=2))
    print(answer)
