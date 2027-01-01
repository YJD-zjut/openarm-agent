"""Offline audit. Only run on CLOSED jobs. No inference or replay."""
import os
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np
from backend import put
from .balance import episode, read, lines, one, diff_ms
from .signals import recall
from .context import highlights


def verify(d,path):
    trace=lines(path/'runtime.jsonl')[0]
    assert trace[0]['stream'] and trace[-1]['event']=='scheduler_closed'
    calls=read(path/'events.json')['calls']
    by_id={c['id']:c for c in calls if c.get('schema')}
    parents={}
    for call in calls:
        if call.get('schema') and call['tool']=='workspace':
            for sub in call['result'].get('components',[]):
                assert sub['id'] not in by_id
                by_id[sub['id']]=dict(sub,i=call['i'])
                parents[sub['id']]=call['id']
    starts={x['cid']:x for x in trace if x['event']=='motion_interval'}
    indicator=path/'indicator.jsonl'
    scene=lines(indicator)[0] if indicator.exists() else []
    records=[]
    checked=set()
    for op in d['operations']:
        cid=op['cid']
        block=starts[cid]
        call=by_id[cid]
        assert call['i']==op['turn'] and call['tool']==op['tool']
        data=call['result']
        bound=op['attempt']==data.get('attempt_id')
        if not bound:
            assert data.get('execution_unknown') and d['controller_isolated']
        frames=[x for x in trace if x.get('call_id')==cid and x['event'] in
                ('early_exposure','stream_exposure','end_exposure')]
        row=dict(turn=op['turn'],cid=cid,attempt=op['attempt'],bound=bound,
                 sim_s=op['sim_s'],samples=[],read_side_ms=0,origin=data.get('from_origin'))
        t=-np.inf
        for frame in frames:
            p=frame['public']
            sid=p['evidence_id']
            assert sid not in checked
            checked.add(sid)
            root=path/'feedback'/sid
            assert p['attempt_id']==op['attempt'] and p['operation']==block['operation']
            assert p['sim_s']>t or frame['event']=='end_exposure' and p['sim_s']==t
            t=p['sim_s']
            assert op['sim_s'][0]<=t+1e-6 and t<=op['sim_s'][1]+1e-6
            assert all(frame[k]==v for k,v in read(root/'source.json').items())
            cameras=('d415',) if frame['event']=='stream_exposure' else ('d415','d435')
            assert set(frame['views'])==set(cameras)
            for name in cameras:
                assert recall(path,sid,name)['sim_s']==t
            if frame['event']!='end_exposure':
                assert block['first_ns']<=frame['sampled_ns']<=frame['published_ns']<=block['last_ns']
                row['read_side_ms']+=diff_ms(frame['published_ns'],frame['sampled_ns'])
            # This schedule annotation is offline only. Colour and actual
            # visibility must be checked on the real image, not assumed here.
            exposure=dict(sim_s=t,source=sid,phase=p['phase'],event=frame['event'],
                scheduled_active=next((x['show'] for x in scene[::-1] if x['sim_s']<t),False) if scene else None,
                chest_sha256=frame['views']['d415']['png_sha256'],
                from_first_ms=diff_ms(frame['sampled_ns'],block['first_ns']),
                capture_ms=diff_ms(frame['published_ns'],frame['sampled_ns']),
                fk=p['tcp_base_m'],projected=p.get('reprojected'))
            row['samples'].append(exposure)
        seq=data.get('sequence')
        if seq is not None:
            src=[x for x in row['samples'] if x['event']!='end_exposure']
            assert seq['samples']==[[x['sim_s'],x['source'],(x['projected'] or {}).get('patches')] for x in src]
            later=op.get('next_actor')
            if later is not None:
                wire=read(path/f'{later}.request.json')
                import json
                view=json.loads(one([m for m in wire['messages']
                    if m.get('tool_call_id')==parents.get(cid,cid) and m['role']=='tool'])['content'])
                if cid in parents:
                    view=one([c for c in view['components'] if c['id']==cid])['result']
                assert view['sequence'] in (seq,highlights(seq))
                row['forwarded_samples']=[s[1] for s in view['sequence']['samples']]
                assert view['from_origin']==row['origin']
        if bound and row['origin']:
            # Compare session origin on wire to independent operation endpoints.
            # One micrometre per rounded position, one more for the reported delta.
            row['readback_rounding_max_mm']=float(np.max(abs(np.array(
                row['origin']['delta_base_mm'])-np.array(op['from_start_mm']))))
        records.append(row)
    files=path/'feedback'
    unbound=sorted(f.name for f in files.iterdir() if f.name not in checked) if files.is_dir() else []
    return dict(job=d['job'],run=d['run'],trace_sha256=sha256((path/'runtime.jsonl').read_bytes()).hexdigest(),
        intervals=records,extra_or_incomplete_archives=unbound,scene_log=scene,
        interpretation='timestamps paired within a run. Simulated geometry and colours are measurements, '
            'not correspondence or confirmation that a model used them. Read-side cost includes render and encoding.')


if __name__=='__main__':
    j,n,p=sys.argv[1:]
    out=Path(os.environ['R04_OUTPUT'])
    result=episode(Path(j),n,Path(p))
    put(out/f'E{n}.json',result)
    frames=verify(result,Path(p))
    put(out/'frames.json',frames)
    print(result['termination'],result['by_role'],[v['from_start_mm'] for v in result['operations']])
    print('images',sum(len(w['samples']) for w in frames['intervals']),frames['extra_or_incomplete_archives'])
