"""OpenArm OF062. Distinguish evidence seen from evidence necessary.

All comparisons are at a *sealed* boundary. The optional one-turn continuation
only invokes the existing local inference transport. No device or dispatcher.
"""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic
import json
import re
import sys
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parent
TREATMENTS={'064':(False,False),'065':(True,False),'066':(False,True),'067':(True,True)}
FIELD='body_only_samples'


def fact(tag,file):
    source=ROOT/('OF'+tag)
    hashes={name:sha for sha,name in (line.split('  ',1) for line in
            (source/'originals.sha256').read_text().splitlines())}
    run=json.loads((source/'report.json').read_bytes())['run']
    p=(Path('runs')/run/file if file.endswith('.request.json') else
       Path('runs/r08-jobs')/('R08OF'+tag)/'requests'/file)
    raw=p.read_bytes()
    assert sha256(raw).hexdigest()==hashes[str(p)]
    return json.loads(raw)


def first():
    assert fact('060','0.wire')==fact('062','0.wire')
    def view(tag):
        w=fact(tag,'1.wire')
        imgs={}
        for m in w['messages']:
            if not isinstance(m['content'],list):continue
            for a in m['content']:
                if a['type']=='text':
                    cam=a['text']
                elif a['type']=='image_url':
                    raw=a['image_url'].pop('url')
                    imgs[cam]=np.asarray(Image.open(BytesIO(b64decode(raw.split(',')[1]))).convert('RGB'))
        cap=w.pop('max_tokens')
        return re.sub(r'(?<![a-f0-9])[a-f0-9]{24,32}(?![a-f0-9])','ID',json.dumps(w,sort_keys=True)),imgs,cap
    a,b,x=view('060')
    c,d,y=view('062')
    assert a==c and b.keys()==d.keys()=={'d415','d435'}
    delta={}
    for camera,img in b.items():
        diff=np.abs(img.astype(np.int16)-d[camera])
        delta[camera]=dict(pixels=int(np.any(diff,axis=2).sum()),
                           maximum=int(diff.max()),mean=float(diff.mean()))
    previews={}
    for tag in ('060','062'):
        call,=fact(tag,'1.raw')['choices'][0]['message']['tool_calls']
        assert call['function']['name']=='prepare_grasp_preview'
        previews[tag]=json.loads(call['function']['arguments'])
    return dict(initial_request_equal=True,first_view_rgb_diff=delta,output_room=[x,y],
                same_remaining_after_masking_ids=True,first_preview=previews)


def variant(q,keep):
    q=deepcopy(q)
    matches=[]
    for m in q['messages']:
        if m['role']=='tool':
            r=json.loads(m['content'])
            if FIELD in r:
                matches.append((m,r))
    (a,single),(b,multi)=matches
    assert single['nominal_route_found'] is False and multi['rows'] and all(
        row['nominal_clear'] is False for row in multi['rows'])
    assert single[FIELD]==multi[FIELD] and single[FIELD]['executed'] is False
    for k in ('operation_number','sim_s','snapshot_id'):
        assert single[k]==multi[k]
    coords=[pt[:2] for pt in single[FIELD]['base_xy_m_and_nearest_edge_mm']]
    for choice,(m,r) in zip(keep,matches,strict=True):
        assert r['executed'] is False and r['dispatch_authorization'] is None
        if not choice:
            r.pop(FIELD)
            m['content']=json.dumps(r,ensure_ascii=False,separators=(',',':'))
    return q,coords,single['snapshot_id']


def proposal(doc,points,snap):
    answer,=doc['choices']
    calls=answer['message'].get('tool_calls') or []
    items=[]
    for tc in calls:
        fn=tc['function']
        try:
            args=json.loads(fn['arguments'])
        except ValueError:
            items.append(dict(name=fn['name'],unparsed=True))
            continue
        if not isinstance(args,dict):
            items.append(dict(name=fn['name'],unparsed=True))
            continue
        pts=args.get('points',[args])
        xy=[[r['x_m'],r['y_m']] for r in pts if isinstance(r,dict)
            and (r.get('frame','base_xy')=='base_xy') and 'x_m' in r and 'y_m' in r] if isinstance(pts,list) else []
        items.append(dict(name=fn['name'],same_view=args.get('snapshot_id')==snap,
                          xy=xy,exact_matches=[pt for pt in xy if pt in points]))
    return items


def audit():
    q=fact('062','29.request.json')
    _,points,snap=variant(q,(True,True))
    for v in TREATMENTS.values():
        other,_,_=variant(q,v)
        for a,b in zip(q['messages'],other['messages'],strict=True):
            if a==b:continue
            original=json.loads(a['content'])
            original.pop(FIELD)
            assert dict(a,content=json.dumps(original,separators=(',',':'),ensure_ascii=False))==b
    variants=[proposal(fact('062',f'{t}.raw'),points,snap) for t in (28,29,30)]
    reply=json.loads(fact('062','30.wire')['messages'][-1]['content'])
    assert reply['snapshot_id']==snap and reply['executed'] is False
    actual=json.loads((ROOT/'OF062/report.json').read_bytes())['operations'][-1]
    assert actual['turn']==30 and actual['status']=='completed' and not actual['partial']
    assert actual['args']==json.loads(fact('062','30.raw')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
    return dict(opening=first(),same_reference_xy=points,actual_28_29_30=variants,
                nominal=[(r['base_xy_m'],r['nominal_clear']) for r in reply['rows']],
                placement_attempt=actual['attempt'],source_turn=29,
                scope='Two identical lists, delivered after #27 and #28. Match is not unique attribution or evidence of reliability.')


def decide(tag):
    from .desktop import Desktop
    p=Path('runs/r08-jobs/R08OF'+tag)
    p.mkdir(mode=0o700)
    raw=fact('062','29.request.json')
    q,pts,snap=variant(raw,TREATMENTS[tag])
    t=monotonic()
    result=Desktop(p/'requests')(q)
    dt=monotonic()-t
    assert not result.get('error'),result.get('error')
    w=json.loads((p/'requests/0.wire').read_bytes())
    if all(TREATMENTS[tag]):assert w==fact('062','29.wire')
    out=dict(tag=tag,single_batch=TREATMENTS[tag],next_only=proposal(result,pts,snap),wall_s=dt,
             usage=result['usage'],source='OF062 #29, local read-only model, never dispatched',
             hashes={f.name:sha256(f.read_bytes()).hexdigest() for f in sorted((p/'requests').iterdir())})
    with (p/'out.json').open('x') as f:json.dump(out,f,allow_nan=False,indent=1)
    print(tag,out['next_only'],result['usage']['total_tokens'],round(dt,3))


def outcomes():
    """No inference. Validate each new answer and test choices on the same
    two offline load reconstructions. Compare with eight observed route probes.
    """
    from .desktop import enc
    from .openarm_audit import assert_binding,digest
    from model import make,table,half,axes
    from plan import Planner,fk,mj
    from transport08 import routes
    from rua_r08m.foundation.probe import scene

    idx={k:v for v,k in (line.split('  ',1) for line in (ROOT/'OF062/originals.sha256').read_text().splitlines())}
    session=Path('runs')/json.loads((ROOT/'OF062/report.json').read_bytes())['run']
    for name in ('config.json','operations.json','stages.json','physics.npz','layout.json'):
        assert digest(session/name)==idx[str(session/name)]
    def read(s):return json.loads((session/(s+'.json')).read_bytes())
    m=make(read('config'))
    op=read('operations')[7]
    before=op['actual_before']
    q=np.array(before['joint_state']['position'])
    stages=read('stages')
    ref=[s for s in stages if s['label']=='close' and s['finished_time']<before['sim_time']][-1]['plane_reference']
    assert ref['applied'] and ref['source']=='encoder FK, calibrated table'
    request=fact('062','29.request.json')
    records=[]
    for tag,keep in TREATMENTS.items():
        out=Path(f'runs/r08-jobs/R08OF{tag}')
        result=json.loads((out/'out.json').read_bytes())
        paths=out/'requests'
        assert {f.name:digest(f) for f in paths.iterdir()}==result['hashes']
        u,coords,snap=variant(request,keep)
        assert snap==op['observation_before']
        meta=json.loads((paths/'0.log').read_bytes())
        assert meta['terminal']=='received' and result['usage']==meta['usage']
        raw=(paths/'0.raw').read_bytes()
        sent=(paths/'0.wire').read_bytes()
        reply=json.loads(raw)
        bound=dict(reply,profile=u['profile'],client_request_id=meta['client_request_id'],capacity=32768)
        assert_binding(u,meta,sent,bound,raw)
        assert meta['input_sha']==sha256(enc(u)).hexdigest()
        assert result['next_only']==proposal(reply,coords,snap)
        if all(keep):
            assert sent==(Path('runs/r08-jobs/R08OF062/requests/29.wire')).read_bytes()
        assert len(result['next_only'])==1 and result['next_only'][0]['same_view']
        assert result['next_only'][0]['name']=='placement_probes'
        records.append(result)
    known={}
    for n in (29,30):
        v=json.loads(fact('062',f'{n}.wire')['messages'][-1]['content'])
        assert v['snapshot_id']==snap and v['sim_s']==before['sim_time']
        known.update((tuple(row['base_xy_m']),row['nominal_clear']) for row in v['rows'])
    site=table+axes[:,2]*half[2]
    pts=sorted(set(known)|{tuple(u) for r in records for u in r['next_only'][0]['xy']})
    reconstruction=[]
    for side in ('left','right'):
        data=mj.MjData(m)
        p=Planner(m)
        latch=scene(session,op,q,data,p,side)
        assert np.max(abs(fk(data)-np.array(before['tcp_pose']['T_base_tcp'])))<1e-9
        rows=[]
        for pt in pts:
            z=site[2]-axes[:2,2]@(np.array(pt)-site[:2])/axes[2,2]
            log=[]
            t=monotonic()
            found=routes(m,data,fk(data)[:3,:3],np.array(pt),z,q[9:16].copy(),p,
                         log,ref['observed_height_m'],lower_tcp_above_table=ref['estimated_offset_m'])
            rows.append(dict(xy_m=pt,found=found is not None,online=known.get(pt),
                             search=[e['result'] for e in log],s=monotonic()-t))
        reconstruction.append(dict(edge=side,latch=latch,rows=rows,
                matched_original=sum(known[r['xy_m']]==r['found'] for r in rows if r['xy_m'] in known)))
    both=[set(r['xy_m'] for r in edge['rows'] if r['found']) for edge in reconstruction]
    for r in records:
        proposed=r['next_only'][0]['xy']
        r['solved_on_both']=[p for p in proposed if all(tuple(p) in s for s in both)]
    return dict(code=Path('runs/R08OF064-067-launch.log').read_text().splitlines()[0],
            source=op['attempt_id'],runs=records,reconstruction=reconstruction,
            scope='Read-only prompts. No new physical motion, no online access to evaluation data. Static plans do not predict success.')


if __name__=='__main__':
    assert __debug__
    if sys.argv[1:] == ['audit']:
        print(json.dumps(audit(),indent=1,allow_nan=False))
    elif sys.argv[1:]==['outcomes']:
        print(json.dumps(outcomes(),indent=1,allow_nan=False))
    elif len(sys.argv)==2 and sys.argv[1] in TREATMENTS:
        decide(sys.argv[1])
    else:raise SystemExit('audit or new one-shot treatment ID')
