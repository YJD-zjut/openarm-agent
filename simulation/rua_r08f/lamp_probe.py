"""Read-only paired model probes. No actor, tool dispatch, scene or synthesized data.

Reinsert an earlier *delivered* D415 sample and/or the original patch measurements
in the first superseded feedback row. No answer, colour, action or fixture selector
is added to the prompt. Only offline input indices refer to the study conditions.
"""
from pathlib import Path
from hashlib import sha256
import json, sys
from time import monotonic
from .desktop import Desktop, ready, enc, hashes
from .openarm_audit import read, digest, assert_binding
from rua_r08m.foundation.context import compact

ROOT=Path(__file__).resolve().parent
CASES=('archive','pixel','patch','both')
# Counterbalance input order between the two reversals and the retained response.
TRIALS=[(tag,CASES[(j+i)%4]) for j in range(4) for i,tag in enumerate(('044','046','047'))]


def inputs(tag):
    bundle=ROOT/('OF'+tag)
    report=read(bundle/'report.json')
    assert report['termination']=='stop' and not report['controller_isolated']
    hashes_by_path={p:h for h,p in (l.split('  ',1) for l in
                    (bundle/'originals.sha256').read_text().splitlines())}
    d=Path('runs')/report['run']
    prior,latest=report['operations'][:2]
    def original(op):
        i=op['next_actor']
        src=d/f'{i}.request.json'
        assert digest(src)==hashes_by_path[str(src)]
        q=read(src)
        assert sha256(enc(q)).hexdigest()==report['history'][i]['input_sha']
        assert hashes(q['messages'])==report['history'][i]['image_sha']
        return q
    src=original(prior)['messages']
    q=original(latest)
    def where(messages):
        i,=[i for i,m in enumerate(messages) if m['role']=='tool' and m['tool_call_id']==prior['cid']]
        return i
    a=where(src)
    j=where(q['messages'])
    full=json.loads(src[a]['content'])
    small=json.loads(q['messages'][j]['content'])
    assert full['attempt_id']==small['attempt_id']==prior['attempt']
    assert 'sequence' not in small
    rgb=src[a+1]['content'][:2]
    assert rgb[0]==dict(type='text',text='in motion d415') and rgb[1]['type']=='image_url'
    index=q['messages'][j+1]
    assert index['role']=='user' and type(index['content'])==str
    assert prior['during']['source'] in index['content']
    assert prior['during']['source']==full['sequence']['samples'][0][1]
    first_digest,=hashes([dict(content=rgb)])
    assert first_digest==prior['during']['hashes'][0]
    treatments={}
    for mode in CASES:
        ms=q['messages'].copy()
        if mode in ('patch','both'):
            ms[j]=dict(ms[j],content=compact(dict(small,sequence=full['sequence'])))
        if mode in ('pixel','both'):
            ms[j+1]=dict(index,content=[dict(type='text',text=index['content']),*rgb])
        treatments[mode]=dict(q,messages=ms)
        assert ms[j+2:]==q['messages'][j+2:] and ms[:j]==q['messages'][:j]
        assert len(hashes(ms))==len(hashes(q['messages']))+(mode in ('pixel','both'))
    assert treatments['archive']==q
    return treatments,dict(run=d.name,turn=latest['next_actor'],source=prior['during']['source'],
                           hash=first_digest,original=report['history'][latest['next_actor']]['sha256'])


def probe():
    if not __debug__:
        raise RuntimeError('assertions required')
    rows=[]
    out=Path('runs/r08-jobs/R08F049')
    ready()
    source={tag:inputs(tag) for tag,_ in TRIALS[:3]}
    out.mkdir()
    journal=out/'requests'
    client=Desktop(journal)
    for i,(tag,mode) in enumerate(TRIALS):
        queries,origin=source[tag]
        q=queries[mode]
        root=out/str(i)
        root.mkdir()
        (root/'origin.json').write_bytes(enc(dict(origin,tag=tag,mode=mode)))
        (root/'input.json').write_bytes(enc(q))
        t=monotonic()
        r=client(q)
        elapsed=monotonic()-t
        (root/'response.json').write_bytes(enc(r))
        log=read(journal/f'{i}.log')
        assert log['terminal']=='received'
        assert_binding(q,log,(journal/f'{i}.wire').read_bytes(),r,(journal/f'{i}.raw').read_bytes())
        if mode=='archive':
            assert log['sha256']==origin['original']
        msg=r['choices'][0]['message']
        tools=msg.get('tool_calls') or []
        row=dict(request=i,source=tag,origin=origin,view=mode,written=False,images=len(log['image_sha']),
            request_hash=log['sha256'],response_hash=log['reply_sha'],s=elapsed,
            usage=log['usage'],utterance=msg.get('content'),candidate_tools=tools,
            finish=r['choices'][0]['finish_reason'])
        rows.append(row)
        (root/'result.json').write_bytes(enc(row))
        print(i,tag,mode,[v['function']['name'] for v in tools],flush=True)
    (out/'summary.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1)+'\n')


if __name__=='__main__':
    if sys.argv[1:] == ['validate']:
        for tag,_ in TRIALS[:3]:
            queries,origin=inputs(tag)
            print(tag,origin['turn'],[len(hashes(q['messages'])) for q in queries.values()])
    elif sys.argv[1:]==['probe']:
        probe()
    else:
        raise SystemExit('validate | probe')
