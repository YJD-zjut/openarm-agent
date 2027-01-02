"""F256. Geometry-only audit. No controller or replay of an unverified dispatch."""
import json
import math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from .carry_view import LoadView,line_samples
from .upstream.ora import osc_transit
from .ledger import digest,lines,check
from .episode_check import run_dir
from rua_r06.quarantine import audit_tail


def run():
    root=run_dir('SF253')
    manifest={n:h for h,n in (l.split('  ',1) for l in
         Path('rua_r08f/F253/originals.sha256').read_text().splitlines())}
    def fixed(name):
        path=root/name
        check(digest(path)==manifest[root.name+'/'+name],'source drift')
        return path
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    ops=lines(fixed('control/audit.jsonl'))
    ack=audit_tail(ev,ops)
    key=ack['unknown']
    state=next(x for x in reversed(ev[:next(i for i,x in enumerate(ev) if x['id']==key)])
               if x['kind']=='sample')
    before=state['state']
    check(before['steps']==ops[-1]['start'] and
          before['contact_checks']==dict(empty=False,supported=False,opposed_recent=True),
          'unbound grasp or view')
    action=ops[-1]['cmd']
    check(action['until_support'] is True and ack['reported']['reported_first']=='payload collision',
          'unmatched fault')
    with np.load(fixed(str(state['source_index'])+'.npz'),allow_pickle=False) as packet:
        check(int(packet['steps'])==before['steps'] and np.array_equal(packet['eef'],before['eef']),
              'stale packet')
        view=LoadView(fixed('source.xml').read_bytes(),packet,closed=True)
    start=view.start
    target=action['xyz']+action['quat']
    # No world labels, presumed successful effect, model contact or evaluator bits.
    high=target[:2]+[start[2]]+target[3:]
    forecast=dict(straight=view.segment(start,target),horizontal=view.segment(start,high),
                  vertical=view.segment(high,target))
    # Comparisons below use execution evidence only after constructing the forecasts.
    recorded=[s for s in lines(fixed('evaluation/a11.jsonl')) if s['key'][0]==key]
    impact=next(i for i,s in enumerate(recorded) if 21 in s['objects']['19']['links'])
    hit=recorded[impact]
    check(hit['index']==ops[-1]['receipt']['first']['sample'],'first contact')
    seq=[s['tcp']+Rotation.from_matrix(np.array(s['basis']).reshape(3,3)@view.site_to_hand
            ).as_quat().tolist() for s in recorded[:impact+1]]
    observed=view.evaluate(seq)
    edge=[]
    for i in range(0,len(seq),25):
        x=seq[i]
        edge.append(dict(sample=i,xyz=x[:3],distance_mm=1000*math.dist(target[:3],x[:3])))
    cmds=[e for e in lines(fixed('clock.jsonl')) if e['kind']=='input' and
                     ops[-1]['start']<e['step']<=ops[-1]['end']]
    delta=np.asarray(target[:3])-np.asarray(start[:3])
    issued=np.asarray([c['u'][:3] for c in cmds])
    check(len(issued)==ops[-1]['end']-ops[-1]['start'],'input coverage')
    axis=delta/np.linalg.norm(delta)
    deviations=[]
    for point in seq:
        v=np.asarray(point[:3])-np.asarray(start[:3])
        deviations.append(float(np.linalg.norm(v-np.clip(v@axis,0,np.linalg.norm(delta))*axis)))
    # Pass the goal as last point. The distance is to the original intended line.
    max_error=osc_transit.path_deviation([start[:3],*[x[:3] for x in seq],target[:3]])
    check(abs(max_error-max(deviations))<1e-9,'line distance')
    return dict(scope='Unverified worker tail only. No confirmed effect, no supervision, no new motion.',
        run=root.name,execution=key,confirmed_before=ack['prefix_count'],snapshot=state['snapshot_id'],
        source=view.source,start=start,target=target,delta_mm=(delta*1000).tolist(),
        input_count=len(issued),unique_translations=np.unique(issued,axis=0).tolist(),
        initial_axis_error_deg=math.degrees(math.acos(np.clip(axis@issued[0]/np.linalg.norm(issued[0]),-1,1))),
        impact=dict(index=hit['index'],t=hit['time'],tcp=hit['tcp'],
            remaining_xy_mm=math.dist(target[:2],hit['tcp'][:2])*1000,
            drop_mm=(start[2]-hit['tcp'][2])*1000,max_line_deviation_mm=max_error*1000,
            observed_objects_m={k:v['xyz'] for k,v in hit['objects'].items()}),
        forecasts=forecast,worker_sweep_to_first_touch=observed,worker_trace=edge)


if __name__=='__main__':
    print(json.dumps(run(),indent=1,allow_nan=False))
