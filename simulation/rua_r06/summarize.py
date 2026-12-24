"""Derive descriptive measures, no success classifier."""
from pathlib import Path
import json,sys
from collections import Counter
from statistics import median


def summarize(d):
    c=d['chain']
    ts=d['turns']
    frames=d['frames']
    live=[f for f in frames if not f['backlog']]
    refused=Counter(x['request'] for x in c['calls'] if x.get('reason')=='unsafe concurrent actions')
    return dict(requests=len(ts),consumed=d['consumed'],cached=sum(t['cached'] for t in ts),
        fresh=sum(t['fresh'] for t in ts),generated=sum(t['completion'] for t in ts),
        no_goal=[t['turn'] for t in ts if not t['goal_verbatim']],
        timings={label:dict(n=len(z),median_prefill_ms=median(z) if z else None) for label,selector in
            [('cache_used',True),('no_cached_tokens',False)]
            for z in [[t['prefill_ms'] for t in ts if bool(t['cached'])==selector]]},
        next_receipts=sum(bool(r['next_wire_receipt']) for r in c['calls']),calls=len(c['calls']),
        top_level_reason_only=refused,operations=c['execution_count'],unlinked=c['not_bound_to_next_wire'],
        frames=len(frames),live=len(live),pre_return=sum(f['before_receipt'] for f in live),
        median_live_read_ms=median(f['ms'] for f in live) if live else None)

if __name__=='__main__':
    print(json.dumps(summarize(json.loads(Path(sys.argv[1]).read_bytes())),indent=2))
