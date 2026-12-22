"""Audit each controlled successor, including unexecuted revisions, from raw packets."""
import base64
import io
import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from r04_event import tap


def check(ok, why):
    if not ok:
        raise ValueError(why)


def one(items):
    item, = items
    return item


def verify(run, packet, *, transport=False):
    n = packet['epoch']
    raw = (run / f'{n}.wire').read_bytes()
    response = (run / f'{n}.response').read_bytes()
    check(sha256(raw).hexdigest() == packet['wire'] and
          sha256(response).hexdigest() == packet['response_sha'], 'packet hashes')
    msg = one(json.loads(response)['choices'])['message']
    if packet['call'] is None:
        check(not msg.get('tool_calls'), 'unexpected call')
    else:
        call = one(msg['tool_calls'])
        f = call['function']
        check([call['id'], f['name'], json.loads(f['arguments'])] == packet['call'], 'call')
    src = packet['source']
    step = src['step']
    p = run / ('0.npz' if step == 10 else 'tap.npz' if step == 75 else f'frame-{step}.npz')
    if transport and src.get('file'):
        name=src['file']
        check(name==Path(name).name and Path(name).stem.isdecimal() and name.endswith('.npz'),'frame name')
        p=run/name
        check(src['capture_ns'] is None,'unexpected file capture')
    elif step != 10:
        check(tap(p, run.name, received_ns=src['received_ns']) ==
              src, 'observation')
    check(src['run']==run.name and src['received_ns'] <= packet['send_ns'] <=
          packet['response_ns'] <= packet['ready_ns'], 'clock')
    messages = json.loads(raw)['messages']
    if transport:
        check(src['evidence']=='sha256:'+sha256(p.read_bytes()).hexdigest(),'source hash')
        check(json.loads(response)['usage']['total_tokens']==packet['spent'],'cost')
        check('Prior displacement m: '+json.dumps(packet['prior'])+f'. Current image step {step}. ' in
              messages[0]['content'],'prior not delivered')
    else:
        check(messages[0]['content'].endswith('Pending world displacement m: ' +
          json.dumps(packet['prior']) + '.'), 'pending not delivered')
    content = messages[-1]['content']
    images = [c['image_url']['url'] for c in content if c['type']=='image_url']
    check(len(images)==2, 'dual images')
    with np.load(p,allow_pickle=False) as frame:
        if transport:
            check(round(float(frame['time'])*20)==step,'frame time')
        for uri,key in zip(images, ('agentview','robot0_eye_in_hand')):
            pixels = np.asarray(Image.open(io.BytesIO(base64.b64decode(uri.split(',')[1]))))
            check(np.array_equal(pixels,frame[key]), 'different wire pixels')
    return sha256(p.read_bytes()).hexdigest()


def audit(run):
    ledger = one(run.glob('?'*32+'.jsonl'))
    events = list(map(json.loads,ledger.read_bytes().splitlines()))
    check(events[-1]['kind']=='end' and not any(events[-1][k] for k in ('unknown','locked')), 'not closed')
    consume = one(r for r in events if r['kind']=='watch_consume')
    review = consume['review']
    clock = list(map(json.loads,(run/'clock.jsonl').read_bytes().splitlines()))
    end = one(r['ns'] for r in clock if r['kind']=='sample' and r['step']==81)
    start = one(r['ns'] for r in clock if r['kind']=='input' and r['step']==11)
    rows,seen = [],set()
    pending = None
    candidate_ids = set()
    for i,h in enumerate(review['history'],1):
        packet = json.loads((run/f'candidate-{i}.json').read_bytes())
        digest = verify(run,packet)
        if i > 1:
            check(previous[1]=='review_at' and previous[2]['step']==packet['source']['step'],
                  'unrequested step')
        check(packet['epoch']==h['epoch']==i and h['prior']==packet['prior']==pending and
              packet['ready_ns']==h['ready_ns'] and h['source_step']==packet['source']['step'], 'history')
        previous = call = packet['call']
        if call:
            check(call[0] not in candidate_ids, 'reused call id')
            candidate_ids.add(call[0])
        kind = None if call is None else call[1]
        check(kind=={'shift':'shift_world','abstain':None,'cancel':'cancel_transfer',
                     'review':'review_at'}[h['kind']], 'action kind')
        delta = None
        if kind == 'review_at':
            delta = call[2].get('pending_m')
            if delta is not None:
                pending = delta
        elif kind == 'shift_world':
            delta = call[2]['delta_m']
        capture = packet['source']['capture_ns']
        rows.append(dict(epoch=i,step=h['source_step'],frame_sha256=digest,
                         repeated_capture=digest in seen,kind=kind,proposed_m=delta,
                         prior_m=h['prior'],ready_minus_pick_end_s=(h['ready_ns']-end)/1e9,
                         captured_and_ready_during_pick=capture is not None and
                         start<=capture<=h['ready_ns']<=end, wire=packet['wire'],
                         response=packet['response_sha']))
        seen.add(digest)
    check(packet==review['packet'] and packet['ready_ns']<=consume['ns'], 'terminal')
    moves = [r for r in events if r['kind']=='g2_intent' and r['tool']=='move'
             and r['wall_ns']>=consume['ns']]
    if kind=='shift_world':
        move = one(moves)
        check([e['cid'] for e in events if e['kind']=='g2_intent' and
               e['cid'] in candidate_ids]==[call[0]],'nonterminal call used')
        check(move['cid']==call[0], 'wrong call dispatched')
        receipt = one(r['result'] for r in events if r['kind']=='receipt' and r['call_id']==call[0])
        execution = one(r for r in events if r['kind']=='execution' and r['id']==receipt['execution'])
        auth = one(r for r in events if r['kind']=='authorized' and r['decision']==execution['decision'])
        cmd = one(r['cmd'] for r in events if r['kind']=='dispatch' and r['execution']==execution['id'])
        goal = (np.asarray(auth['before']['eef']) + delta).tolist()
        check(goal==cmd['xyz']==move['args']['xyz_m'] and receipt['status']=='motion_completed','goal')
    else:
        check(not moves and not any(e['kind']=='g2_intent' and e['cid'] in candidate_ids
                                     for e in events),'unexpected motion')
    holds = [r for r in events if r['kind']=='handoff_checked' and r['end']-r['start']<12]
    for h in holds:
        signal = json.loads((run/f"yield-{h['start']}.json").read_bytes())
        check(signal==dict(start=h['start'],epoch=h['epoch'],ready_ns=review['ready_ns'])
              and h['ready'] and h['ns']>=review['ready_ns'], 'yield')
    return dict(run=run.name,ledger=sha256(ledger.read_bytes()).hexdigest(),
                turns=rows,verified_moves_after_consume=len(moves),
                shortened_wait_steps=[h['end']-h['start'] for h in holds])


if __name__=='__main__':
    result={}
    for base,ids in zip(sys.argv[1:],(range(8,14),range(20,26)),strict=True):
        for i in ids:
            tag=f'R05D{i:03}'
            folder=Path(base)/'runs'
            log=folder/'r05-jobs'/f'{tag}.log'
            result[tag]=audit(folder/Path(log.read_text().splitlines()[0]).name)
    print(json.dumps(result,indent=2))
