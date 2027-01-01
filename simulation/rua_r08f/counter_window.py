"""Closed custody samples: one donor exposure, or a non-authorizing notice.

No scene, action handler, robot state or access to any actuator. Actor requests
are reconstructed from archived input; a tool proposal is never dispatched.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import sys
import numpy as np
from .area_probe import fact, proposal
from .desktop import Desktop, enc
from .episode_check import check
from .gap_audit import records
from .openarm_audit import assert_binding, images, digest
from .optical_probe import section
from .routing import CUSTODY

# Id -> actual source of its in-motion camera pair. No side read.
DONORS = {'128':'127', '129':'123', '130':'125'}
CASES = (*DONORS, '131')
NOTICE = ('The previous assistant reply was only a tool name in plain text. '
          'No tool was called and nothing was executed from that reply. '
          'You can return a structured tool call or state your final answer or uncertainty.')


def inputs(tag):
    if tag == '131':
        # PyRUA-Duplex offers an interaction repair when no call is present.
        # Here we never interpret a word as an executable command.
        q=fact('125','4.request.json')
        end,=fact('125','4.raw')['choices']
        msg=end['message']
        tools={f['function']['name'] for f in q['tools']}
        check(end['finish_reason']=='stop' and msg.get('content') in tools and
              not msg.get('tool_calls') and not msg.get('function_call'),'bare name')
        q['messages'].extend([msg,dict(role='user',content=[dict(type='text',text=NOTICE)])])
        return q,dict(base='OF125 #4, after literal reply',name=msg['content'],notice=NOTICE)
    donor=DONORS[tag]
    local=fact('127','3.request.json')
    source=fact(donor,('3' if donor=='127' else '4')+'.request.json')
    original=deepcopy(local)
    for req in (local,source):
        check(req['messages'][1]==dict(role='user',content=CUSTODY),'task')
    with np.load(BytesIO(records('127')[2]('physics.npz'))) as x, np.load(
            BytesIO(records(donor)[2]('physics.npz'))) as y:
        n=np.count_nonzero(x['time']<=8.381)
        check(n==838 and set(x)==set(y) and all(np.array_equal(x[k][:n],y[k][:n]) for k in x),
              'not the same sampled prefix')
    msg,dst,pair=section(local)
    _,src,cam=section(source)
    check('uncommitted' not in dst and msg is local['messages'][7],'side-free origin')
    a,b=dst['feedback_during'],src['feedback_during']
    pa,pb=a['reprojected'],b['reprojected']
    pa['patches']=pb['patches']
    dst['sequence']['samples'][0][2]=pb['patches']
    # Only source labels are remapped into this immutable copy. Compare
    # all other sample fields and subsequent measurements exactly.
    verify=deepcopy(a)
    for key in ('attempt_id','evidence_id'):
        verify[key]=b[key]
    verify['reprojected']['snapshot']=pb['snapshot']
    check(verify==b,'different sample')
    for l,r in zip(dst['sequence']['samples'],src['sequence']['samples'],strict=True):
        check((l[0],l[2])==(r[0],r[2]),'different later data')
    pair[:4]=cam[:4]
    msg['content']=json.dumps(dst,separators=(',',':'),ensure_ascii=False)
    before,after=images(original),images(local)
    delta=[i for i,(x,y) in enumerate(zip(before,after,strict=True)) if x!=y]
    check(len(after)==6 and delta==([] if donor=='127' else [2]),'image pairing')
    check((local==original)==(donor=='127'),'sham')
    return local,dict(base='OF127 #3',donor=donor,exposure=b['evidence_id'],local=a['evidence_id'],
                      motion_rows=int(n),pair=after[2:4],changed_images=delta,
                      exposure_s=b['sim_s'],patches=pb['patches'])


def follow(q,response):
    choice,=response['choices']
    m=choice['message']
    tc=m.get('tool_calls') or []
    if choice['finish_reason']!='tool_calls' or len(tc)!=1:return
    c=tc[0]
    if c.get('type')!='function' or not c.get('id') or c['function']['name']!='get_robot_snapshot':return
    try:
        if json.loads(c['function']['arguments'])!={}:return
    except (TypeError,ValueError):
        return
    if c['id'] in [k['id'] for x in q['messages'] for k in x.get('tool_calls',[])]:return
    # No control advance. Restore only the native journal projection and
    # original matched snapshot. Keep the actual assistant's entire text.
    req=fact('127','4.request.json')
    old= fact('127','3.request.json')
    new=req['messages']
    check(new[:2]==old['messages'][:2] and new[3:6]==old['messages'][6:9] and
          new[6]==fact('127','3.raw')['choices'][0]['message'] and
          new[7]['tool_call_id']==new[6]['tool_calls'][0]['id'] and
          json.loads(new[7]['content'])['operation_number']==1,'recorded transition')
    new[4:6]=q['messages'][7:9]
    new[6]=m
    new[7]['tool_call_id']=c['id']
    return req


def check_inputs():
    check(__debug__,'normal interpreter')
    q=inputs('128')[0]
    check(follow(q,fact('127','3.raw'))==fact('127','4.request.json'),'unaltered continuation')
    check(follow(q,fact('127','4.raw')) is None,'no continuation after stop')
    check(follow(q,fact('123','5.raw')) is None,'no other calls')
    for tag in CASES:
        q,m=inputs(tag)
        print(tag,m['base'],m.get('changed_images'),sha256(enc(q)).hexdigest()[:16])


def probe(tag,verify=False):
    check(__debug__ and tag in CASES,'case')
    q,details=inputs(tag)
    root=Path('runs/r08-jobs/R08OF'+tag)
    folder=root/'requests'
    if not verify:
        model=Desktop(folder)
    turns=[]
    for i in range(2):
        p=folder/str(i)
        if not verify:
            response=model(q)
        raw=p.with_suffix('.raw').read_bytes()
        wire=p.with_suffix('.wire').read_bytes()
        meta=json.loads(p.with_suffix('.log').read_bytes())
        if verify:
            response=dict(json.loads(raw),client_request_id=meta['client_request_id'],
                          profile=q['profile'],capacity=32768)
        assert_binding(q,meta,wire,response,raw)
        if tag=='128' and i==0:
            check(wire==enc(fact('127','3.wire')),'unchanged control')
        ch,=response['choices']
        turns.append(dict(sent=sha256(wire).hexdigest(),raw=sha256(raw).hexdigest(),
             finish=ch['finish_reason'],text=ch['message'].get('content'),
             calls=proposal(response,[],None),cost=response['usage'],
             total_s=(meta['reply_ns']-meta['received_ns'])*1e-9))
        if tag=='131' or i:break
        q=follow(q,response)
        if q is None:break
    check(len(list(folder.glob('*.log')))==len(turns),'requests')
    return dict(details,turns=turns,actions=0,scope='off-policy proposals only')


def main(cmd):
    if cmd=='inputs':return check_inputs()
    if cmd=='seal':
        for tag in CASES:
            root=Path('runs/r08-jobs/R08OF'+tag)
            check((root/'exit').read_text().strip()=='0','job')
            r=probe(tag,True)
            check(json.loads((root/'proposal.json').read_bytes())==r,'transcript')
            folder=Path(__file__).parent/('F'+tag)
            folder.mkdir()
            (folder/'report.json').write_text(json.dumps(dict(r,code=(root/'code').read_text().strip(),
                    start=(root/'start').read_text().strip(),end=(root/'end').read_text().strip()),indent=1))
            (folder/'originals.sha256').write_text(''.join(f'{digest(a)}  {a}\n' for a in sorted(
                root.rglob('*')) if a.is_file()))
        return
    r=probe(cmd)
    with Path('runs/r08-jobs/R08OF'+cmd+'/proposal.json').open('x') as f:json.dump(r,f,indent=1)
    print(cmd,[(a['finish'],[c['name'] for c in a['calls']]) for a in r['turns']],flush=True)


if __name__=='__main__':
    main(sys.argv[1])
