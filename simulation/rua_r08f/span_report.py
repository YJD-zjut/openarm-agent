"""One local generation per arm. No command interpreter or physical session."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
import http.client
import json
import os
from r01_v2_count import usage
from rua_r08m.foundation.controls import check_sensor
from .area_probe import fact
from .gap_audit import records
from .desktop import enc,hashes,adapt,ready
from .cell_view import compact,exact
from .stream import _collect


def prepare(tag,row):
    h,d,get=records(tag)
    n=row['turn']+1
    q=fact(tag,str(n)+'.request.json')
    log=fact(tag,str(n)+'.log')
    assert log['terminal']=='received' and log['submitted'] and log['input_sha']==sha256(enc(q)).hexdigest()
    raw=fact(tag,str(n)+'.raw')
    assert raw['model']=='qwen4' and raw['id']
    original=fact(tag,str(n)+'.wire')
    assert sha256(enc(original)).hexdigest()==log['sha256'] and original['stream'] is True
    src=hashes(original['messages'])
    assert src==log['image_sha']==hashes(q['messages'])
    anchor=[p['samples'][0]['anchor'] for p in h['landing']['carries']
            if row['lift']<p['operation']<=row['place'] and p['samples']]
    imgs=[sha256(get('feedback/'+b['evidence_id']+'/d415.png')).hexdigest() in src
          for b in row['seen']['endpoints']]
    present=[sha256(get(s+'d415.png')).hexdigest() in src for s in anchor]
    a=deepcopy(q)
    msg=next(m for m in reversed(a['messages']) if m['role']=='tool')
    block=json.loads(msg['content'])
    assert compact(block)==msg['content']
    c,=[c for c in block['components'] if c['id']==row['cid']]
    r=c['result']
    assert c['tool']=='place_on_support' and r['status']=='completed' and 'surface_span' not in r
    assert r['operation_number']==row['place'] and r['feedback_end']['evidence_id']==row['seen']['endpoints'][1]['evidence_id']
    check_sensor(row['seen'])
    r['surface_span']=row['seen']
    msg['content']=compact(block)
    new,measured=adapt(a)
    assert new and hashes(new['messages'])==src
    # Prove the exact wire after removing just the additional observation and
    # resetting the variable output budget. Tool results and image bytes survive.
    b=deepcopy(new)
    b['max_tokens']=original['max_tokens']
    m=next(m for m in reversed(b['messages']) if m['role']=='tool')
    revised=json.loads(m['content'])
    candidate,=[c for c in revised['components'] if c['id']==row['cid']]
    assert exact(candidate['result'].pop('surface_span'),row['seen'])
    m['content']=compact(revised)
    assert enc(b)==enc(original)
    return dict(tag=tag,turn=n,cid=row['cid'],history_id=raw['id'],
                images=src,lift_place_present=imgs,carry_origins_present=present,
                previous_finish=raw['choices'][0]['finish_reason']),{
        'original':(enc(original),log['expected']),'span':(enc(new),measured['expected'])}


def ask(folder,wire,expected,ids):
    folder.mkdir()
    (folder/'input.wire').write_bytes(wire)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None)
    try:
        begin=monotonic_ns()
        (folder/'submit').write_text(str(begin))
        c.request('POST','/v1/chat/completions',wire,{'Content-Type':'application/json'})
        r=c.getresponse()
        with (folder/'evidence.sse').open('xb') as out:
            if r.status!=200:
                out.write(r.read())
                raise ValueError('non-200 completion')
            body,calls,meta=_collect(r,out,lambda *_:None)
        (folder/'reply.raw').write_bytes(body)
        end=monotonic_ns()
    finally:
        c.close()
    ans=json.loads(body)
    assert ans['model']=='qwen4' and ans['id'] not in ids
    ids.add(ans['id'])
    usage(expected,ans,output_limit=json.loads(wire)['max_tokens'])
    msg=ans['choices'][0]['message']
    result=dict(input_sha=sha256(wire).hexdigest(),response_sha=sha256(body).hexdigest(),
        response=ans['id'],finish=meta['finish'],calls=len(calls),public=msg.get('content'),
        usage=ans['usage'],start=begin,end=end,seconds=(end-begin)*1.e-9)
    (folder/'receipt.json').write_text(json.dumps(result,allow_nan=False))
    return result


def run(job):
    baseline=Path(__file__).parent/'F377'
    data=(baseline/'report.json').read_bytes()
    digest=sha256(data).hexdigest()
    assert digest+'  runs/r08-jobs/R08OF377/report.json' in (baseline/'originals.sha256').read_text().splitlines()
    here=ready()
    cases=[prepare(t['tag'],p) for t in json.loads(data)['trials'] for p in t['pairs'] if p.get('seen')]
    assert len(cases)==9
    seen={c['history_id'] for c,_ in cases}
    for i,(case,variants) in enumerate(cases):
        order=['original','span'][::1 if i%2==0 else -1]
        case['order']=order
        for v in order:
            case[v]=ask(job/(case['tag']+'-'+v),*variants[v],seen)
    return dict(job=job.name,code=(job/'code').read_text().strip(),deploy=here,source=digest,
                scope='One turn each. Stream collected without an actor or dispatch. Not a new physical trial.',
                executed=False,requests=len(cases)*2,cases=[c for c,_ in cases])


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF378'
    print(json.dumps(run(job),allow_nan=False,indent=1))
