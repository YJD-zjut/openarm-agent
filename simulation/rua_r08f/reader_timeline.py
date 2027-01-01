"""Link local actor tool calls to concurrent read-only proposals, then to the next wire.
No actor import or inference. A timely report is not a causal or stopping claim.
"""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json
import sys

from .episode_check import check, unique


def raw_proposals(msg):
    return [dict(call_id=x['id'],tool=x['function']['name'],raw_arguments=x['function']['arguments'])
            for x in msg.get('tool_calls') or []]


def ensure_retired(trace, closing, proposed, reply, successor):
    # Proposal withdrawal changes bookkeeping only. No controller state implied.
    check(closing['proposals']==proposed,'changed proposals')
    if closing['reason']=='new_decision':
        check(successor is not None and raw_proposals(successor)==closing['decision'],'changed successor')
    else:
        check(closing['reason']=='episode_closed' and not closing['decision'],'no successor')
    ids=[a['call_id'] for a in proposed]
    check(len(ids)==len(set(ids)),'duplicate draft')
    for cid in ids:
        marks=[x for x in trace if x['event']=='runtime_call' and x['cid']==cid]
        check(len(marks)==1 and marks[0]['stage']=='withdrawn' and
              reply['reply_ns']<=marks[0]['host_ns']<=closing['host_ns'],'live draft or bad retirement')


def chain(op, interval, exposure, reply, actor=None, query=None, answer=None, request=None,
          closing=None, proposals=None):
    mid=op.get('side',{}).get('sample',op['during'])
    check((interval['attempt'],interval['cid'],interval['turn'])==(op['attempt'],op['cid'],op['turn']),'operation')
    sample=exposure['public']
    check((sample['attempt_id'],sample['evidence_id'],exposure['call_id'])==
          (op['attempt'],mid['source'],op['cid']),'snapshot')
    start,end=interval['first_ns'],interval['last_ns']
    receipt=interval['returned_ns']
    a=exposure['sampled_ns']
    check(start<=a<=exposure['published_ns']<=end<=receipt,'exposure')
    def ms(t):return round((t-end)*1e-6,3)
    out=dict(turn=op['turn'],tool=op['tool'],attempt=op['attempt'],source=mid['source'],
             phase=sample['phase'],status=op['status'],capture_ms=ms(a),available_ms=ms(exposure['published_ns']),
             movement_span_ms=ms(end)-ms(start),return_ms=ms(receipt),read=None)
    if actor is not None:
        check(request is not None and actor['turn']==op['next_actor'] and actor['role']=='actor'
              and receipt<=actor['submit_ns']<=actor['reply_ns'],'next turn')
        out.update(next_turn=actor['turn'],next_request_ms=ms(actor['submit_ns']),
                   next_reply_ms=ms(actor['reply_ns']),next_calls=actor.get('calls'))
    if reply is None:
        check('side' not in op,'unlinked side')
        return out
    k=op['side']['turn']
    check(query and query['turn']==reply['turn']==k and query['role']=='proposal'
          and reply['rid']==query['request_id'] and reply['cid']==op['cid']
          and query['image_sha']==mid['hashes'],'draft binding')
    intent,sent,back,ready,join=(reply['submit_ns'],query['submit_ns'],query['reply_ns'],
                                reply['reply_ns'],reply['join_ns'])
    check(exposure['published_ns']<=intent<=sent<=back<=ready<=join and receipt<=join,'clock')
    check((ready<=end)==op['side']['before_last_step']==reply['before_last_step'],'late')
    # No streaming telemetry assumed for this HTTP endpoint.
    q=dict(turn=k,model_intent_ms=ms(intent),wire_submitted_ms=ms(sent),wire_reply_ms=ms(back),
           complete_ms=ms(ready),join_ms=ms(join),transport_started_in_motion=sent<end,
           complete_before_last=ready<=end,completion_tokens=query['usage']['completion_tokens'],
           request_sha=query['sha256'],delivery='no next actor',assessment=answer)
    if proposals is not None:
        q['uncommitted_calls']=proposals
    out['read']=q
    if actor is not None:
        check(join<=actor['submit_ns'],'reply after actor request')
        linked=[]
        parent_ids={c['id'] for m in request['messages'] for c in m.get('tool_calls') or []
                    if c['function']['name']=='workspace'}
        for v in request['messages']:
            if v.get('role')!='tool':
                continue
            data=json.loads(v['content'])
            if v['tool_call_id']==op['cid']:
                linked.append(data.get('uncommitted',{}))
            elif v['tool_call_id'] in parent_ids:
                linked.extend(z['result'].get('uncommitted',{}) for z in data.get('components',[])
                              if z['id']==op['cid'] and z['result'].get('attempt_id')==op['attempt'])
        check(len(linked)<=1,'ambiguous read delivery')
        seen=any(r.get('calls',[])==(proposals or []) and r.get('text')==answer and r.get('draft_turn')==k and
             (r.get('source')==mid['source'] or r.get('source')==sample) and r.get('ready_before_last_step')==(ready<=end)
             for r in linked)
        q.update(delivery='exact' if seen else 'not matched')
        if closing is not None:
            check(closing['draft_turn']==k and closing['turn']==actor['turn'] and
                  closing['reason']=='new_decision' and closing['proposals']==(proposals or []),'wrong retirement')
            q['retired_after_next_response']=True
    return out


def evidence(tag):
    folder=Path('rua_r08f')/('OF'+tag)
    r=json.loads((folder/'report.json').read_bytes())
    check(r['job']=='R08OF'+tag and r['binding']['feedback'] in ('visual','samples','live','serial'),'isolated observer scope')
    d=Path('runs')/r['run']
    entries=[s.split('  ',1) for s in (folder/'originals.sha256').read_text().splitlines()]
    hashes={name:h for h,name in entries}
    check(len(entries)==len(hashes),'ambiguous manifest')
    def get(p):
        raw=(d/p).read_bytes()
        check(sha256(raw).hexdigest()==hashes[str(d/p)],p)
        return raw
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    check(trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished'] and
          all(e['run']==d.name for e in trace),'unclosed scheduler')
    def table(label,key='cid'):
        return unique([e for e in trace if e['event']==label],key)
    blocks=table('motion_interval')
    exposures=table('early_exposure','call_id')
    replies=table('draft_reply')
    h=r['history']
    rows=[]
    for op in r['operations']:
        if 'during' not in op:
            check('side' not in op,'missing source')
            continue
        cid=op['cid']
        n=op.get('next_actor')
        actor=request=query=answer=close=proposals=None
        if n is not None:
            actor=h[n]
            request=json.loads(get(f'{n}.request.json'))
        if 'side' in op:
            k=op['side']['turn']
            query=h[k]
            response=json.loads(get(f'{k}.response.json'))['choices'][0]['message']
            answer=response.get('content')
            wire=json.loads(get(f'{k}.request.json'))
            if wire['tools']:
                parent=json.loads(get(str(op['turn'])+'.request.json'))
                check(wire['tools']==parent['tools'],'draft tool schema')
                proposals=raw_proposals(response)
            else:
                check(not raw_proposals(response),'visual side invented tools')
            match=[e for e in trace if e['event']=='draft_closed' and e['draft_turn']==k]
            if match:close,=match
            if proposals is not None:
                check(close is not None,'missing provisional settlement')
                successor=None if close['turn'] is None else json.loads(
                    get(str(close['turn'])+'.response.json'))['choices'][0]['message']
                ensure_retired(trace,close,proposals,replies[cid],successor)
        frame=exposures[cid]
        selected=op.get('side',{}).get('sample')
        if selected:
            frame,=[e for e in trace if e['event'] in ('stream_exposure','early_exposure')
                    and e['call_id']==cid and e['public']['evidence_id']==selected['source']]
            check(frame['views']['d415']['png_sha256']==selected['hashes'][1] and
                  sha256(get(selected['snapshot']+'d415.png')).hexdigest()==selected['hashes'][0],
                  'selected images')
        rows.append(chain(op,blocks[cid],frame,replies.get(cid),actor,query,answer,request,close,proposals))
    side=[a['read'] for a in rows if a['read']]
    check(len(side)==len(replies)==r['cost'].get('proposal_requests',0),'orphan')
    return dict(job=r['job'],run=r['run'],code=r['code'],cost=r['cost'],end=r['termination'],
                rows=rows,before=sum(x['complete_before_last'] for x in side),
                on_wire=sum(x['delivery']=='exact' for x in side),
                delivery=Counter(x['delivery']for x in side),
                note='Times in wall ms relative to last sampled control of that segment. '
                     'Neither first token, attention, causation nor in-flight redirection inferred.')


if __name__=='__main__':
    print(json.dumps([evidence(k) for k in sys.argv[1:]],indent=1,allow_nan=False,ensure_ascii=False))
