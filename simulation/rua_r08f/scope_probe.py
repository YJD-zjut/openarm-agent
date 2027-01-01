"""Fixed, single-decision contrasts on a captured post-motion photograph.

None of the model outputs are executed. Only the current question and/or
presentation of already visible measurements may vary. The latest-only
contrast uses OF141, which had no side model, text plan or prior goal copy.
"""
import json
from hashlib import sha256
from pathlib import Path
import sys

from .area_probe import fact,proposal
from .desktop import Desktop,enc
from .episode_check import check
from .openarm_audit import assert_binding,images,digest
from .routing import CUSTODY, CURRENT
from .trace_view import project,referenced

CASES={
    # tag: original run, request, latest-only, transpose
    '149':('141',4,False,False),'150':('141',4,True,False),
    '151':('141',4,False,True), '152':('141',4,True,True),
    '153':('144',5,False,False),'154':('144',5,False,True),
    '155':('143',4,False,False),'156':('143',4,False,True),
    '157':('147',5,False,False),'158':('147',5,False,True),
    '159':('141',4,False,True),'160':('141',4,True,True),
    '161':('143',4,False,True),'162':('147',5,False,True),
}


def inputs(tag):
    base,k,current,view=CASES[tag]
    q=fact(base,f'{k}.request.json')
    ms=q['messages']
    original=fact(base,f'{k}.wire')
    check(ms[1]==dict(role='user',content=CUSTODY) and CURRENT!=CUSTODY,'original instruction')
    if base=='141':
        check(all('uncommitted' not in json.loads(v['content']) for v in ms if v['role']=='tool') and not any(m.get('content') for m in
              ms if m['role']=='assistant'),'old intent on wire')
    if current:
        check(base=='141','would leave a previous instruction in the proposal')
        ms[1]=dict(ms[1],content=CURRENT)
    note=None
    if view:
        if int(tag)>=159:
            old=fact(base,'1.wire')
            snapshot=[m for m in old['messages'] if m['role']=='tool']
            ms,note=referenced(ms,{m['tool_call_id']:json.loads(m['content']) for m in snapshot})
        else:
            ms,note=project(ms)
        check(note and len(ms[-1]['content'])==5,'not eligible')
        q=dict(q,messages=ms)
    check(images(original)==images(q),'different image payload/order')
    stripped=[{a:b for a,b in m.items() if a!='reasoning_content'} for m in ms]
    if view:
        stripped[-1]=dict(stripped[-1],content=stripped[-1]['content'][:-1])
    if current:
        stripped[1]=dict(stripped[1],content=CUSTODY)
    check(stripped==original['messages'],'extra change')
    snap=json.loads(ms[-2]['content'])['snapshot_id']
    return q,dict(base=base,turn=k,latest_only=current,transpose=view,evidence=note,
                  first_input=sha256(enc(q)).hexdigest(),images=images(q),snapshot=snap)


def probe(tag,verify=False):
    q,scope=inputs(tag)
    root=Path('runs/r08-jobs/R08OF'+tag)
    req=root/'requests'
    if not verify:
        response=Desktop(req)(q)
    raw=(req/'0.raw').read_bytes()
    sent=(req/'0.wire').read_bytes()
    meta=json.loads((req/'0.log').read_bytes())
    if verify:
        response=dict(json.loads(raw),client_request_id=meta['client_request_id'],
                      profile=q['profile'],capacity=32768)
    assert_binding(q,meta,sent,response,raw)
    if not (scope['transpose'] or scope['latest_only']):
        check(sent==enc(fact(scope['base'],str(scope['turn'])+'.wire')),'not identical')
    check(len(list(req.glob('*.log')))==1,'duplicate request')
    choice,=response['choices']
    return dict(scope,calls=proposal(response,[],scope['snapshot']),text=choice['message'].get('content'),
            finish=choice['finish_reason'],cost=response['usage'],actions=0,
            wall_s=(meta['reply_ns']-meta['received_ns'])*1e-9,
            wire=sha256(sent).hexdigest(),reply=sha256(raw).hexdigest())


def main(argv):
    if not __debug__:
        raise RuntimeError('audit needs assertions')
    if argv==['inputs']:
        for tag in CASES:
            print(tag,inputs(tag)[1]['first_input'][:12])
        return
    for tag in argv:
        check(tag in CASES,'unregistered case')
        root=Path('runs/r08-jobs/R08OF'+tag)
        check((root/'exit').read_text().strip()=='0','job')
        out=probe(tag,True)
        check(json.loads((root/'proposal.json').read_bytes())==out,'receipt')
        doc=dict(out,code=(root/'code').read_text().strip(),start=(root/'start').read_text().strip(),
                 end=(root/'end').read_text().strip())
        folder=Path(__file__).parent/('F'+tag)
        folder.mkdir()
        (folder/'report.json').write_text(json.dumps(doc,ensure_ascii=False,indent=1))
        (folder/'originals.sha256').write_text(''.join(f'{digest(a)}  {a}\n'
                for a in sorted(root.rglob('*')) if a.is_file()))
        print(tag,doc['finish'],[x['name']for x in doc['calls']],str(doc['text'])[:70])


if __name__=='__main__':
    if sys.argv[1]=='run':
        tag=sys.argv[2]
        if not __debug__ or tag not in CASES:raise ValueError('case')
        out=probe(tag)
        with Path('runs/r08-jobs/R08OF'+tag+'/proposal.json').open('x') as f:json.dump(out,f)
        print(tag,out['finish'],[x['name']for x in out['calls']],flush=True)
    else:
        main(sys.argv[1:])
