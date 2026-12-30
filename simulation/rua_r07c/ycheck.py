"""Exit-only diagnostic. A region midpoint is a comparator, not a grasp target."""
import json, sys
from pathlib import Path
from rua_r07c.replay import replay


def audit(folder):
    root=Path('runs')/json.loads((folder/'session_cost.json').read_text())['run']
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end' and not events[-1]['unknown']
    y_by_time={r['time']:r['objects']['19']['xyz'][1] for r in
               map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()) if r['terminal']}
    samples={e['snapshot_id']:e['state']['time'] for e in events if e['kind']=='sample'}
    for row in replay(folder):
        q=row['q']
        time=samples[q['snapshot_id']]
        if time not in y_by_time:
            yield dict(query=q,turn=row['turn'],missing_reference=True)
            continue
        y=y_by_time[time]
        result=dict(query=q,turn=row['turn'],time=time,reference_y_mm=y*1000,
                    point_error_mm=1000*(row['point'][1]-y),outside_mm=row.get('outside_mm'))
        bounds=row['region'].get('inner_world_min_max_m')
        if bounds:
            low,high=(a[1] for a in bounds)
            result.update(inner_mid_error_mm=1000*((low+high)/2-y),
                          inner_span_mm=(high-low)*1000,clipped=row['region']['clipped_by_frame'])
        yield result


if __name__=='__main__':
    print(json.dumps(list(audit(Path(sys.argv[1]))),allow_nan=False,indent=2))
