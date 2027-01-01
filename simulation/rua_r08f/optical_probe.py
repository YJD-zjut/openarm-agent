"""F109–111. Frozen, off-policy counterfactuals. No dispatcher or simulator.

Use exactly one captured intermediate exposure and the matching measurements
in a copy of the previous model history. The two motion-free continuations
can ask for the true, unaltered end snapshot. Never submit any model action.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import sys
from pathlib import Path
import numpy as np
from .area_probe import fact,proposal
from .desktop import enc,Desktop
from .episode_check import check
from .gap_audit import records
from .openarm_audit import assert_binding,images,digest


DONOR={'109':'102','110':'098','111':'101'}


def section(q):
    m=q['messages']
    i,=[i for i,v in enumerate(m) if v['role']=='tool' and '"sequence"' in v['content']]
    x=json.loads(m[i]['content'])
    cam=m[i+1]['content']
    check([u.get('text') for u in cam[::2]]==['in motion d415','in motion d435','d415','d435'],'camera order')
    f=x['feedback_during']
    seq=x['sequence']['samples']
    check(f['sim_s']==seq[0][0]==.7 and f['phase']=='approach' and
          f['reprojected']['patches']==seq[0][2] and f['evidence_id']==seq[0][1] and
          f['attempt_id']==x['attempt_id'],'sample identity')
    return m[i],x,cam


def case(label):
    donor=DONOR[label]
    q=fact('102','3.request.json')
    msg,dst,pair=section(q)
    old=deepcopy(q)
    _,source,image=section(fact(donor,('3' if donor=='102' else '4')+'.request.json'))
    same=0
    with np.load(BytesIO(records('102')[2]('physics.npz'))) as a, np.load(
            BytesIO(records(donor)[2]('physics.npz'))) as b:
        same=int(np.count_nonzero(a['time']<=8.381))
        check(same==838 and all(np.array_equal(a[k][:same],b[k][:same]) for k in
                  ('time','qpos','qvel','ctrl')),'different physical history')
    info=source['feedback_during']
    patches=info['reprojected']['patches']
    dst['feedback_during']['reprojected']['patches']=patches
    dst['sequence']['samples'][0][2]=patches
    msg['content']=json.dumps(dst,separators=(',',':'),ensure_ascii=False)
    pair[:4]=image[:4]
    # Bind the optical sample to the original isolated history only *inside*
    # the counterfactual. Keep the external map, never rewrite either source.
    verify=deepcopy(dst['feedback_during'])
    for key in ('attempt_id','evidence_id'):
        verify[key]=info[key]
    verify['reprojected']['snapshot']=info['reprojected']['snapshot']
    check(verify==info,'non-optical change')
    for p,r in zip(dst['sequence']['samples'],source['sequence']['samples'],strict=True):
        check((p[0],p[2])==(r[0],r[2]),'series mismatch')
    before=images(old)
    after=images(q)
    check(len(before)==len(after)==6 and before[:2]==after[:2] and before[4:]==after[4:],'non-event change')
    check((q==old)==(donor=='102'),'sham')
    original=json.loads(q['messages'][3]['content'])
    spec=json.loads(fact('102','1.raw')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
    check(original['snapshot_id']==spec['snapshot_id'] and 'uncommitted' not in dst,'bind')
    y=original['surfaces'][spec['view']][spec['index']]['top'][1]
    return q,dict(label=label,base='OF102 #3',donor=donor,
        source_key=info['evidence_id'],local_key=dst['feedback_during']['evidence_id'],
        pre_y_m=y,prior_xy=spec['destination'],same_motion_rows=same,first_input=sha256(enc(q)).hexdigest(),
        real_in_motion_pair=after[2:4],changed_images=[i for i,(b,a) in enumerate(zip(before,after)) if b!=a],
        fixture='counterfactual history, remapped first sample only, no tool execution')


def continuation(q,doc):
    choice,=doc['choices']
    msg=choice['message']
    calls=msg.get('tool_calls') or []
    if len(calls)!=1 or calls[0]['function']['name']!='get_robot_snapshot':return None
    call=calls[0]
    if not call.get('id') or json.loads(call['function']['arguments'])!={}:return None
    new=fact('102','4.request.json')
    old=fact('102','3.request.json')
    check([i for i,(b,a) in enumerate(zip(old['messages'],new['messages'])) if b!=a]==[3],'prior compact')
    check(new['messages'][10]==fact('102','3.raw')['choices'][0]['message'] and
          new['messages'][11]['tool_call_id']==new['messages'][10]['tool_calls'][0]['id'],'recorded transition')
    new['messages'][8:10]=q['messages'][8:10]
    new['messages'][10]=msg
    new['messages'][11]['tool_call_id']=call['id']
    return new


def audit_inputs():
    q,_=case('109')
    check(continuation(q,fact('102','3.raw'))==fact('102','4.request.json'),'matching control')
    check(continuation(q,fact('102','4.raw')) is None,'non-snapshot')
    check(continuation(q,{'choices':[{'message':{}}]}) is None,'answer')
    return [case(tag)[1] for tag in DONOR]


def probe(label,check_only=False):
    q,r=case(label)
    job=Path('runs/r08-jobs/R08OF'+label)
    folder=job/'requests'
    if not check_only:
        model=Desktop(folder)
    turns=[]
    for i in range(2):
        p=folder/str(i)
        if not check_only:
            response=model(q)
        raw=p.with_suffix('.raw').read_bytes()
        wire=p.with_suffix('.wire').read_bytes()
        meta=json.loads(p.with_suffix('.log').read_bytes())
        if check_only:
            response=dict(json.loads(raw),client_request_id=meta['client_request_id'],
                          profile=q['profile'],capacity=32768)
        assert_binding(q,meta,wire,response,raw)
        source_wire=enc(fact('102',f'{i+3}.wire'))
        if label=='109' and i==0:
            check(wire==source_wire,'original wire')
        snap=None if i==0 else json.loads(q['messages'][11]['content'])['snapshot_id']
        turns.append(dict(raw=sha256(raw).hexdigest(),sent=sha256(wire).hexdigest(),
            proposal=proposal(response,[],snap),cost=response['usage'],
            total_s=(meta['reply_ns']-meta['received_ns'])*1e-9))
        if i==1:break
        q=continuation(q,response)
        if not q:break
    check(len(list(folder.glob('*.log')))==len(turns),'calls')
    return dict(r,turns=turns)


def main(cmd):
    check(__debug__,'normal interpreter')
    if cmd=='inputs':
        print(json.dumps(audit_inputs(),indent=1))
        return
    if cmd=='seal':
        for x in DONOR:
            root=Path('runs/r08-jobs/R08OF'+x)
            check((root/'exit').read_text().strip()=='0','worker')
            r=probe(x,True)
            check(json.loads((root/'optical.json').read_bytes())==r,'decision')
            p=Path(__file__).parent/('F'+x)
            p.mkdir()
            (p/'report.json').write_text(json.dumps(dict(r,code=(root/'code').read_text().strip(),
                    start=(root/'start').read_text().strip(),end=(root/'end').read_text().strip()),indent=1))
            (p/'originals.sha256').write_text(''.join(f'{digest(a)}  {a}\n' for a in sorted(
                root.rglob('*')) if a.is_file()))
        return
    path=Path('runs/r08-jobs/R08OF'+cmd)
    r=probe(cmd)
    with (path/'optical.json').open('x') as f:json.dump(r,f,indent=1)
    print(cmd,[t['proposal'] for t in r['turns']],flush=True)


if __name__=='__main__':
    main(sys.argv[1])
