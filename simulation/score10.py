"""Offline only. Targets for the four preregistered scenes are at index zero."""
from evaluate import Path,read,np,json,evaluate
from summarize import row
import sys,csv

def score(f):
    a=row(f)
    e=read(f/'events.json')
    w=read(f/'window.json')
    cfg=read(f/'config.json')
    v=read(f/'evaluation.json')['objects']
    t=v[0]
    pos=np.load(f/'physics.npz')['qpos'][40]
    addr=read(f/'layout.json')['block0']
    xy=pos[addr:addr+2]
    r=[c['result'] for c in e['calls'] if c['tool']=='locate_object' and 'estimate' in c['result']]
    d=float(np.linalg.norm(xy-r[0]['estimate']['top'][:2])) if r else None
    nominal=any(c['result'].get('options') for c in e['calls'])
    physical=t['placed'] and all(x['excursion_m']<=.005 for x in v[1:]) and not w['interrupted']
    strict=physical and not a['partial'] and all(x['status']=='completed' for x in read(f/'operations.json'))
    return dict(case=cfg['case'],run=f.name,first_xy_error_m=d,located=d is not None and d<=.020,preview=nominal,held_samples=t['hold_samples_max'],end_placed=physical,strict=strict,zone_m=t['zone_error_m'],**{k:a[k] for k in 'end operations partial requests calls errors prompt cached output reasoning model_s tools_s wall_s sim_s'.split()})
if __name__=='__main__':
    rows=[score(Path('runs')/read(p)['run']) for p in sorted(Path('runs/desktop10').glob('*/run.json'))]
    w=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
