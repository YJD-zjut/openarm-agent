"""Offline OpenArm native exchange adapter to the existing raw Memory value shape.

No evaluator, action replay, success label, online injection or new storage engine.
"""
import json
from hashlib import sha256
from pathlib import Path

from rua_r05m.session_binding import check_identity, check_progress, fingerprint


def delivered(root, turn, call_id, journal, run_tag):
    root, journal = Path(root), Path(journal)
    if type(turn) is not int or turn < 0 or not isinstance(call_id,str) or not call_id:
        raise ValueError('explicit native turn/call required')
    hashes={}

    def load(name):
        raw=(root/name).read_bytes();hashes[name]=sha256(raw).hexdigest()
        return json.loads(raw)

    events=load('events.json')
    if events.get('termination') not in ('stop','delivery_unknown','execution_unknown','safety_stop','exception'):
        raise ValueError('terminal original episode required')
    wire,response=load(f'{turn}.request.json'),load(f'{turn}.response.json')
    after,next_response=load(f'{turn+1}.request.json'),load(f'{turn+1}.response.json')
    journal_hashes={}
    for request,packet in ((wire,response),(after,next_response)):
        if packet.get('error') or packet.get('delivery')!='reply_received':
            raise ValueError('complete received native response required')
        rid=packet.get('client_request_id')
        if not isinstance(rid,str) or len(rid)!=32 or any(c not in '0123456789abcdef' for c in rid):
            raise ValueError('native request identity required')
        raw=(journal/(rid+'.jsonl')).read_bytes()
        journal_hashes[rid+'.jsonl']=sha256(raw).hexdigest()
        records=[json.loads(s)for s in raw.splitlines()]
        if any(r.get('request_id')!=rid for r in records):
            raise ValueError('mixed journal request identity')
        def one(kind):
            rows=[r for r in records if r.get('event')==kind]
            if len(rows)!=1:raise ValueError('unique '+kind+' required')
            return rows[0]
        post,accepted,terminal=one('post_intent'),one('accepted'),one('transport_response')
        if post['run_id']!=run_tag or records[-1]!=terminal:
            raise ValueError('wrong run or unresolved transport')
        if fingerprint(dict(request,client_request_id=rid))!=post.get('payload_fingerprint'):
            raise ValueError('native request fingerprint mismatch')
        check_identity(accepted['identity'],rid,run_tag,post['endpoint'])
        original={k:v for k,v in packet.items()if k!='delivery'}
        if fingerprint(original)!=terminal['response_fingerprint']:
            raise ValueError('native response fingerprint mismatch')
        samples=[r['worker_event']for r in records if r.get('event')=='sample']
        if not samples:raise ValueError('missing completed progress')
        check_progress(dict(identity=accepted['identity'],progress=samples[-1],response=original),accepted['identity'])
    calls=[c for c in response['choices'][0]['message'].get('tool_calls',[])if c['id']==call_id]
    echoed=[c for m in after['messages']if m['role']=='assistant'
            for c in m.get('tool_calls',[])if c['id']==call_id]
    replies=[m for m in after['messages']if m.get('role')=='tool'and m.get('tool_call_id')==call_id]
    actual=[c for c in events['calls']if c['i']==turn and c['id']==call_id]
    if len(calls)!=1 or calls!=echoed or len(replies)!=1 or len(actual)!=1:
        raise ValueError('exact native call/delivery record required')
    call=calls[0];feedback=json.loads(replies[0]['content'])
    if actual[0]['tool']!=call['function']['name'] or actual[0]['result']!=feedback:
        raise ValueError('native feedback mismatch')
    content=dict(request=dict(tool=call['function']['name'],arguments=json.loads(call['function']['arguments'])),
                 feedback=feedback,tool_was_offered=call['function']['name']in
                 {t['function']['name']for t in wire.get('tools',[])},
                 scope='Original model-visible native request/feedback only. Receipt validity is not physical truth, correct behavior, task success or learning eligibility.')
    provenance=dict(run=root.name,run_tag=run_tag,turn=turn,call_id=call_id,
                    native_model=response.get('model'),requested_model=wire.get('model'),
                    extraction='researcher copied terminal native exchange',
                    verification='submitted payload fingerprints, accepted identity, completed progress and received response fingerprints; original native/next-wire call and feedback equality',
                    limitations='No authenticated adversarial-log provenance. Payload digest covers the submitted wire only, not the worker-rendered prompt. Caller supplies original episode/journal pairing; file hashes are integrity records, not trust certification.',
                    source_hashes=hashes,journal_hashes=journal_hashes)
    json.dumps([content,provenance],allow_nan=False)
    return content,dict(body='OpenArm.native.sim',tool=call['function']['name']),provenance
