"""Static audit of public geometry on the OF060 batches. No motion, no replay.

First use only encoder/plane data. Then measure false positives/negatives against
two offline reconstructions at the original joint configuration. No world-state
or binary acceptance test goes back into the policy.
"""
from pathlib import Path
import json
from collections import Counter
from time import perf_counter
import numpy as np
from plan import fk, Planner, mj
from model import make, table, half, axes
from transport08 import routes
from rua_r08m.foundation.probe import scene
from rua_r08m.foundation.plane import offset
from rua_r08m.foundation.controls import check_sensor
from rua_r08m.foundation.signals import observable
from .area import _bank, sample_points
from .openarm_audit import digest


def audit():
    root=Path(__file__).parent/'OF060'
    meta=json.loads((root/'report.json').read_bytes())
    folder=Path('runs')/meta['run']
    manifest={k:v for v,k in (l.split('  ',1) for l in (root/'originals.sha256').read_text().splitlines())}
    for n in ('physics.npz','layout.json','config.json','stages.json','operations.json',
              'runtime.jsonl','events.json','history.json'):
        assert digest(folder/n)==manifest[str(folder/n)]
    def read(n): return json.loads((folder/(n+'.json')).read_bytes())
    m=make(read('config'))
    ops=read('operations')
    stages=read('stages')
    results=[]
    ev=read('events')['calls']
    a,=[i for i in ev if i['i']==62]
    trace=[json.loads(v) for v in (folder/'runtime.jsonl').read_text().splitlines()]
    u,=[r for r in trace if r.get('stage')=='unknown']
    assert a['id']==u['cid'] and a['tool']=='visible_regions' and a['result']['error']=='stale_snapshot'
    assert not any(t.get('stage')=='committed' and t.get('tool')=='execute_robot_action'
                   and t.get('host_ns')>u['host_ns'] for t in trace)
    assert len(ops)==17
    for e in ev:
        if e['tool']!='placement_probes': continue
        v=e['result']
        op=ops[v['operation_number']]
        before=op['actual_before']
        assert v['sim_s']==before['sim_time'] and op['observation_before']==v['snapshot_id']
        assert v['executed'] is False and v['rows'] and all(r.get('nominal_clear') is False for r in v['rows'])
        q=np.array(before['joint_state']['position'])
        ref=[s for s in stages if s['label']=='close' and s['finished_time']<v['sim_s']][-1]['plane_reference']
        assert ref['applied'] and ref['source']=='encoder FK, calibrated table'
        high,low=ref['observed_height_m'],ref['estimated_offset_m']
        now=offset(np.array(before['tcp_pose']['T_base_tcp']))
        public=observable(before)['joint_state']
        check_sensor(public)
        t=perf_counter()
        sample=_bank(tuple(public['position']),high,low)
        elapsed=perf_counter()-t
        xy=sample_points().tolist()
        items=[v[:2] for v in sample['base_xy_m_and_nearest_edge_mm']]
        requested=[r['base_xy_m'] for r in v['rows']]
        site=table+half[2]*axes[:,2]
        trials=[]
        for side in ('left','right'):
            d=mj.MjData(m)
            p=Planner(m)
            latch=scene(folder,op,q,d,p,side)
            assert np.max(abs(fk(d)-np.asarray(before['tcp_pose']['T_base_tcp'])))<1.e-9
            rows=[]
            for pt in requested+xy:
                projected=site[2]-axes[:2,2]@(np.array(pt)-site[:2])/axes[2,2]
                log=[]
                ok=routes(m,d,fk(d)[:3,:3],np.array(pt),projected,q[9:16].copy(),
                       p,log,high,lower_tcp_above_table=low)
                rows.append(dict(xy=pt,solved=ok is not None,failures=dict(Counter(r['result'] for r in log))))
            trials.append(dict(phase=side,closure=latch,rows=rows))
        static=[a['xy'] for a,b in zip(*(r['rows'] for r in trials),strict=True) if a['solved'] and b['solved']]
        results.append(dict(turn=e['i'],call=e['id'],t=v['sim_s'],height=[high,low],tcp_vs_same_surface_mm=(now-low)*1000,
                     actor_xy=requested,sample=sample,sample_s=elapsed,approx=trials,solved_both=static,
                     intersection=[a for a in static if a in items],disputed=[b for b in items if b not in static]))
    return dict(run=folder.name,first_unknown=u,op_count=len(ops),batches=results,
                held_without_descent=dict(first_refusal_m=offset(np.array(ops[6]['actual_before']['tcp_pose']['T_base_tcp'])),
                  closure_m=low,no_motion_after_6=all(o['actual_before']['sim_time']==o['actual_after']['sim_time']==ops[5]['actual_after']['sim_time']
                                   for o in ops[6:]),reasons=Counter(o['reason'] for o in ops[6:])),
                scope='Static bounds only. Payload reconstruction for audit, not available to actor. No authorization.')


if __name__=='__main__':
    print(json.dumps(audit(),allow_nan=False,indent=1))
