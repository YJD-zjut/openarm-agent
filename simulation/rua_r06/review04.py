"""Partial E04 handoff arithmetic check. This does not replace raw-source replay."""
import json,subprocess,sys,hashlib
from collections import Counter
from pathlib import Path


def review(repo,revision):
    def read(name):
        raw=subprocess.check_output(['git','show',revision+':research/r06_monitor/E04/'+name],cwd=repo)
        return json.loads(raw),hashlib.sha256(raw).hexdigest()
    water,wh=read('watermark/water.json')
    frontier,fh=read('frontier/frontier.json')
    rows=water['rows']
    assert len({r['identity']['request_id'] for r in rows})==len(rows)
    assert all(r['identity']['run_id']=='R05M-M05-R06E04' for r in rows)
    changes=[x for r in rows for x in r['changes']]
    assert water['summary']['terminal']==len(rows)
    assert water['summary']['changes']==len(changes)
    assert water['summary']['decreases']==sum(not x['increased'] for x in changes)
    assert water['summary']['strictly_bracketed_increases']==sum(x['increased'] and x['within_prefill_to_first_decode'] for x in changes)
    assert water['summary']['largest_observed_worker_peak_bytes']==max(r['last_worker_peak_bytes'] for r in rows)
    assert all(r['sample_count']==2 and r['sample_phases']==['before_generate','after_generate'] for r in rows)
    fr=frontier['rows']
    assert len({r['call'] for r in fr})==len(fr)
    assert all(r['kind']==('high_outside' if r['margins_m'][0]<0 else 'low_only_outside' if r['margins_m'][1]<0 else 'both_inside') for r in fr)
    assert sum(r['n'] for r in frontier['summary'])==len(fr)
    return dict(revision=revision,source_hashes=dict(water=wh,frontier=fh),
        arithmetic='consistent',requests=len(rows),sample_phases=water['summary']['sample_phases'],
        changes=len(changes),within_prefill=water['summary']['strictly_bracketed_increases'],
        placement_queries=len(fr),placement_groups=dict(Counter(r['kind'] for r in fr)),
        raw_replay=False,scope='Uploaded derived tables and producer code only. Raw requests, events and allocations not in this check. No task, safety, reachability, peak-isolation or behavior verdict.')


if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1]),sys.argv[2]),indent=2))
