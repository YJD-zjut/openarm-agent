"""Read-only two-object physical audit. No planner, renderer, or Agent input."""
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
from plan import PADS


def read(path):
    return json.loads(path.read_bytes())


def spans(t, mask):
    """Elapsed time between recorded endpoints. A lone positive sample spans 0."""
    i = np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)
    return [dict(first_s=float(t[a]), last_s=float(t[b-1]), n=int(b-a),
                 span_s=float(t[b-1]-t[a])) for a,b in i]


def window(t, xyz, rows, name, start, end):
    ix = (t >= start-1e-9) & (t <= end+1e-9)
    if not ix.any():
        raise ValueError("missing motion window")
    q = xyz[ix]
    at = t[ix]
    pairs = [{v for pair in rows[i] if name in pair for v in pair if v != name}
             for i in np.flatnonzero(ix)]
    table = np.array(['front_table' in r for r in pairs])
    fingers = np.array([len(r & PADS) for r in pairs])
    hold = spans(at, ~table & (fingers == 2))
    rest = spans(at, table & (fingers == 0))
    return dict(start_xyz_m=q[0].tolist(), end_xyz_m=q[-1].tolist(), samples=len(q),
                actual_first_s=float(at[0]), actual_last_s=float(at[-1]),
                bound_to_last_sample_s=max(0., float(end-at[-1])),
                max_z_change_m=float((q[:,2]-q[0,2]).max()),
                xy_change_m=float(np.linalg.norm((q[-1]-q[0])[:2])),
                max_drift_m=float(np.linalg.norm(q-q[0],axis=1).max()),
                table_samples=int(table.sum()), touched_by_fingers=int((fingers>0).sum()),
                other_contact_names=sorted(set.union(*pairs)-PADS-{'front_table'}),
                bilateral_off_table=hold, table_no_fingers=rest,
                rest_at_window_end_s=rest[-1]['span_s'] if rest and table[-1] and not fingers[-1] else None)


def review(job, root):
    witness = read(job/'result.json')
    assert witness['run'] == root.name and witness['model_requests']==0
    operations = read(root/'operations.json')
    layout = read(root/'layout.json')
    stages = read(root/'stages.json')
    rows = read(root/'contacts.json')
    with np.load(root/'physics.npz', allow_pickle=False) as buf:
        t, q = buf['time'].reshape(-1), buf['qpos']
    assert len(t)==len(q)==len(rows) and (np.diff(t)>0).all()
    assert np.isfinite(q).all() and set(layout)=={'block0','block1'}
    assert len(operations)==2*len(witness['boundaries'])
    assert len(set(o['attempt_id'] for o in operations))==len(operations)
    assert not [r for r in witness['records'] if r['tool']=='check_placement' and r['op']!=r['op_after']]
    out = dict(run=root.name, witness_terminal=witness['terminal'],
               operation_count=len(operations), last_sample_s=float(t[-1]),
               max_sample_interval_s=float(np.diff(t).max()),
               files={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir()) if p.is_file()},
               windows=[])
    previous = operations[0]['actual_before']['sim_time']
    for k,op in enumerate(operations,1):
        a,b = op['actual_before'], op['actual_after']
        assert a['run_id']==b['run_id']==root.name and a['sim_time']==previous
        assert b['sim_time']>previous and op['operation_number']==k
        assert op['status']=='completed' and not op['halted']
        previous=b['sim_time']
    for idx, boundary in enumerate(witness['boundaries']):
        first,last = operations[2*idx:2*idx+2]
        assert first['tool']=='execute_grasp_attempt' and last['tool']=='place_on_support'
        assert boundary['operation']==2*idx+2 and not boundary['locked']
        assert boundary['allowed'] is None and boundary['payload'] is None
        begin,end = first['actual_before']['sim_time'], last['actual_after']['sim_time']
        assert boundary['time']==end
        scope=[s for s in stages if 'actual_tcp' in s and s['initial_time']>=begin-1e-9
               and s['finished_time']<=end+1e-9]
        rel, = [s for s in scope if s['label']=='release']
        wd, = [s for s in scope if s['label']=='withdraw']
        assert wd['initial_time']>=rel['finished_time']-1e-9
        delta=np.subtract(wd['actual_tcp'],rel['actual_tcp'])[:3,3]
        win=dict(start_s=begin,end_s=end, stages=[s['label'] for s in scope],
                 release_end_s=rel['finished_time'], tcp_release_to_retreat_m=delta.tolist(),
                 objects={name:window(t,q[:,i:i+3],rows,name,begin,end) for name,i in layout.items()})
        out['windows'].append(win)
    return out


if __name__=='__main__':
    d=Path(os.environ['R04_OUTPUT'])
    for label,run in [('TWO1','10ec075228e94869945ef27d5b4ecd37'),
                      ('TWO4','7b48d10e7e2b4b859f7c6f42c251e1d6')]:
        report=review(d.parent/('M05-R06'+label),Path('runs')/run)
        (d/(label+'.json')).write_text(json.dumps(report,indent=2,allow_nan=False))
        for j,w in enumerate(report['windows']):
            print(label,j+1,'TCP dZ mm',round(w['tcp_release_to_retreat_m'][2]*1000,3))
            for name,x in w['objects'].items():
                print(name,'rise xy drift mm',*[round(1000*x[f],4) for f in
                     ('max_z_change_m','xy_change_m','max_drift_m')],
                     'touch',x['touched_by_fingers'],'others',x['other_contact_names'],
                     'longest lifted s',round(max((b['span_s'] for b in x['bilateral_off_table']),default=0),4),
                     'rest s',x['rest_at_window_end_s'])
