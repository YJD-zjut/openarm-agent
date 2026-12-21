"""Read only after both autonomous batches closed; do not merge protocols into a rate."""
from pathlib import Path
import os,json,hashlib
from collections import Counter
from rua_r04a.reconcile import read

out=Path(os.environ['R04_OUTPUT'])
j=out.parent
summary={}
with (out/'bridge.tsv').open('x') as index:
    for job,tags,family in [('26','AB','11'),('27','C','11'),('28','D','11'),('36','AB','12')]:
        for tag in tags:
            src=j/('R04M-RA'+job)
            assert (src/'exit').read_text().strip().endswith(' 0')
            r=read(src/(tag+'.json'))
            server=j/('R04M-SVC'+family+'G'+str('ABCD'.index(tag)))/'server'
            for f in sorted(server.iterdir()):
                if f.suffix in ('.wire','.response') or f.name in ('monitor_stop.json','ready.json','hashes','registration','exit'):
                    print(hashlib.sha256(f.read_bytes()).hexdigest(),f.stat().st_size,f.relative_to(j),sep='\t',file=index)
            calls=r['calls']
            flags=Counter()
            for c in calls:
                if c['error']=='stale_snapshot':
                    flags['missing_snapshot' if not c['args'].get('snapshot_id') else 'supplied_snapshot']+=1
                if c['feedback_at'] is None:flags['no_later_wire']+=1
            t=r['turns']
            info=r['summary']
            s='RA'+('13' if family=='11' else '34')+tag
            info.update(stale_and_delivery=flags,explicit_capture_requests=sum(
                c['name'] in ('watch_camera','watch_pixel') or 'record_views' in c['args'] for c in calls),
                completed_model_s=sum(x['seconds'] or 0 for x in t if x['usage']),
                max_accounted_prompt=max(x['usage']['prompt_tokens'] for x in t if x['usage']),
                final_service=t[-1]['status'],final_reason=t[-1]['reason'],
                event_period_snapshots=[c['sid'] for c in r['captures'] if 1.5<=c['t']<4],
                both_images_with_reply=sum(all(v['generated'] for v in c['views'].values()) for c in r['captures']),
                captures=len(r['captures']),actor=r['physical']['agency'])
            summary[s]=info
            print(s,info['requests'],info['known_tokens'],info['strict'],flags,
                  info['explicit_capture_requests'],info['max_accounted_prompt'],info['final_reason'])
(out/'summary.json').write_text(json.dumps(summary,indent=2))
