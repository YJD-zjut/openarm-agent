"""I01/I02/I04: Monitor's readonly analysis of paired, signal and pull cases.
Only original files; no imports from Scientist's scoring or runtime.
"""
import base64
from hashlib import sha256
from io import BytesIO
import json
import math
import sys

import numpy as np
from PIL import Image

from .contrast14 import load, OUT, SRC
from .event_chain import independent


def one(rows):
    val, = rows
    return val


def images(msg):
    for v in msg['content'] if isinstance(msg.get('content'), list) else ():
        if v['type'] == 'image_url':
            raw = base64.b64decode(v['image_url']['url'].split(',')[1], validate=True)
            yield np.array(Image.open(BytesIO(raw)).convert('RGB'))


def supplied(msg, value):
    """Exact string in a delivered role, including nested JSON tool output."""
    s = msg.get('content')
    if not isinstance(s, str) or msg['role'] not in ('tool','user'):
        return False
    return value in s or json.dumps(value, ensure_ascii=False)[1:-1] in s or json.dumps(value)[1:-1] in s


def physical(p, body):
    obj = p['objects'][str(body)]
    table = any(set(pair[2:4]) == {body, 1} for pair in p['pairs'])
    assert table == (1 in obj['links'])
    # Separate opposing Panda finger groups; not the number of contact points.
    contacts = [(g, ok) for g,b,ok in p['fingers'] if b == body]
    sides = {g >= 16 for g,ok in contacts if ok}
    return dict(xyz=obj['xyz'], gap=obj['clearance'], t=p['time'], tcp=p['tcp'],
                any=bool(contacts), table=table, free=len(sides)==2 and not table)


def span(points, body):
    seq = [physical(p, body) for p in points]
    first, last = seq[0], seq[-1]
    high = [s for s in seq if s['free']]
    tail = []
    for s in reversed(seq):
        if s['any'] or not s['table']:
            break
        tail.append(s)
    # Also distinguish net movement from movement after clearing 30 mm.
    over = next((s for s in high if s['xyz'][2]-first['xyz'][2] > .03), None)
    gap_over = next((s for s in high if s['gap'] > .03), None)
    def dy(s):
        return 1000 * (last['xyz'][1] - s['xyz'][1])
    return dict(samples=len(seq), finger=sum(s['any'] for s in seq),
                table=sum(s['table'] for s in seq), free=len(high),
                peak_center_lift_mm=max((1000*(s['xyz'][2]-first['xyz'][2]) for s in high),default=None),
                after_lift_y_mm=None if over is None else dy(over),
                peak_clearance_mm=max((s['gap'] * 1000 for s in high), default=None),
                start=first, end=last, net_y_mm=dy(first),
                after_clear_y_mm=None if gap_over is None else dy(gap_over),
                tail_s=last['t'] - tail[-1]['t'] if tail else None,
                tail_drift_mm=max((1000*math.dist(s['xyz'],tail[-1]['xyz']) for s in tail),default=None),
                tail_relative_to_end_mm=max((1000*math.dist(s['xyz'],last['xyz']) for s in tail),default=None),
                max_drift_mm=max(1000*math.dist(s['xyz'],first['xyz']) for s in seq))


def signal(c, by, wire, calls, rows):
    directory = SRC/c['tag']
    digest = {line.split(None,1)[1]:line.split()[0]
              for line in (directory/'originals.sha256').read_text().splitlines()}
    def raw(name):
        data = (directory/name).read_bytes()
        assert sha256(data).hexdigest() == digest[c['run']+'/'+name], name
        return data
    def read(name):
        return json.loads(raw('r06-opinion/'+name))
    start, ret = one(by('watch_start')), one(by('watch_return'))
    cid = start['call_id']
    segment = one(row for row in rows if row['call']==cid)
    close = c['ops'][segment['op']]
    assert close['action']=='close' and ret['call_id']==cid
    request, record = read('inflight-1.json'), read('candidate-1.json')
    reply = read('1.response')
    side = read('1.wire')
    assert not side['tools'] and side['messages'][1]['content']==one(by('current_user_task'))['task']
    assert not reply['choices'][0]['message'].get('tool_calls')
    assert all(record[k]==v for k,v in request.items())
    assert request['call_id']==cid and record['wire']==digest[c['run']+'/r06-opinion/1.wire']
    text = reply['choices'][0]['message']['content']
    assert record['response_sha']==digest[c['run']+'/r06-opinion/1.response']
    assert record['spent']==reply['usage']['total_tokens']
    src = record['source']
    step = src['step']
    assert src['run']==c['run'] and close['start'] < step <= close['end']
    npz = raw('r05-frame-%d.npz'%step)
    assert 'sha256:'+sha256(npz).hexdigest()==src['evidence']
    picture = side['messages'][-1]
    side_frames = list(images(picture))
    with np.load(BytesIO(npz),allow_pickle=False) as f:
        assert len(side_frames)==2 and f['step']==step and f['capture_ns']==src['capture_ns']
        assert f['time']==src['sim_s']
        for k,v in json.loads(picture['content'][0]['text']).items():
            assert np.array_equal(f[k],v)
        for k,v in zip(('agentview','robot0_eye_in_hand'),side_frames):
            assert np.array_equal(f[k],v)
    # Check the raw current-command interval; clocks are monotonic ns on one host.
    clock = [json.loads(x) for x in c['content'][c['run']+'/clock.jsonl'].splitlines()]
    evt = [r for r in clock if close['start']<r['step']<=close['end']]
    sample = one(e for e in evt if e['step']==step and e['kind']=='sample')
    pub = one(e for e in evt if e['step']==step and e['kind']=='publish')
    assert sample['sim']==src['sim_s'] and sample['eef']==src['state']['eef']
    inp = max(e['ns'] for e in evt if e['kind']=='input')
    end = max(e['ns'] for e in evt if e['kind']=='sample')
    assert start['started_ns']<=src['capture_ns']<=pub['ns']<=record['send_ns']<=record['response_ns']<=record['ready_ns']
    assert end <= ret['returned_ns']
    watch = (read('background.json') if by('watch_reference') else one(by('watch_result')))
    assert watch['text']==text and watch['call_id']==cid and watch['task']==start['task']
    assert watch['evidence']==src['evidence']
    n = segment['turn']
    delivered = [t for t,w in wire.items() if any(supplied(m,text) for m in w['messages'])]
    first_delivery=min(delivered,default=None)
    ref_turns=[]
    available=[]
    assert not delivered or first_delivery>n
    def tm(t):
        return one(r['wall_ns'] for r in by('preflight') if r['turn']==t)
    readback = None
    if by('watch_reference'):
        ref = one(by('watch_reference'))['reference']
        ref_turns=[t for t,w in wire.items() if any(supplied(m,ref) for m in w['messages'])]
        available=[t for t in ref_turns if any(x['function']['name']=='read_review' for x in wire[t]['tools'])]
        assert ref_turns and min(ref_turns)>n and available
        if by('review_read'):
            rc = one(by('review_read'))
            rn, fn = calls[rc['call_id']]
            assert fn['name']=='read_review' and json.loads(fn['arguments'])==dict(reference=ref)
            assert rc['result']['review']==watch and rc['result']['reference']==ref
            assert any(supplied(m,ref) for m in wire[rn]['messages'])
            assert rn<min(delivered) and record['ready_ns']<=rc['wall_ns']
            readback = dict(turn=rn, reference=ref, read_ns=rc['wall_ns'])
        else:
            assert not delivered and not any(f['name']=='read_review' for _,f in calls.values())
            def has_text(v):
                if isinstance(v,str):return text in v or json.dumps(text,ensure_ascii=False)[1:-1] in v
                if isinstance(v,list):return any(map(has_text,v))
                if isinstance(v,dict):return any(map(has_text,v.values()))
                return False
            assert not any(map(has_text,wire.values()))
    else:
        assert delivered
    # Independently test red/blue transitions, including opposite direction.
    # A fixed initial patch is not an object tracker. Keep out-of-patch changes.
    first = next(im for m in wire[1]['messages'] for im in images(m))
    r,g,b = first.astype('int16').transpose(2,0,1)
    mask = (b>r+50)&(b>g+50)
    assert mask.any()
    def describe(im):
        assert im.shape==first.shape
        rr,gg,bb = im.astype('int16').transpose(2,0,1)
        return dict(hash=sha256(im.tobytes()).hexdigest(), count=int(mask.sum()),
                    red=int(((rr>gg)&(rr>bb)&mask).sum()),
                    blue=int(((bb>gg)&(bb>rr)&mask).sum()),
                    marked_green_anywhere=int(((gg>rr+50)&(gg>bb+50)).sum()))
    frames = {}
    for t,w in wire.items():
        for m in w['messages']:
            if m['role']!='user' or not isinstance(m['content'],list):continue
            label = m['content'][0].get('text','')
            label=label.removeprefix('Historical capture, not current. ')
            if not label.startswith('{"snapshot":'):continue
            img = next(images(m),None)
            if img is None:continue
            meta = json.JSONDecoder().raw_decode(label)[0]
            snap = meta.get('snapshot',{})
            if not isinstance(snap,dict) or not snap.get('snapshot_id'):continue
            frames.setdefault(snap['snapshot_id'],dict(first_wire=t,**describe(img)))
    pts = [p for p in c['points'] if p['key'][0]==segment['id']]
    nearest = min(pts,key=lambda p:abs(p['time']-src['sim_s']))
    assert abs(nearest['time']-src['sim_s'])<1e-6
    # Opinion truth at exposure is not truth inferred from the eventual end.
    observed=[physical(p,19) for p in pts]
    deltas={k:next((1000*(s['t']-src['sim_s']) for s in observed if s[k]),None)
            for k in ('any','free')}
    return dict(mode=start['mode'], sample=step, close_turn=n, call=cid, capture=src,
                first_box_contact_minus_exposure_sim_ms=deltas['any'],
                first_opposed_no_table_minus_exposure_sim_ms=deltas['free'],
                side_to_main_delivery=one(r['wall_ns'] for r in by('delivery')
                    if r['wire']==by('preflight')[first_delivery-1]['wire']) if delivered else None,
                next_delivery_minus_ready_ms=(by('delivery')[n]['wall_ns']-record['ready_ns'])/1e6,
                rendering=[x for x in clock if x['kind']=='renderer_change_after_sample'],
                input_ns=inp, last_sample_ns=end, returned_ns=ret['returned_ns'],
                send_ns=record['send_ns'], ready_ns=record['ready_ns'],
                send_minus_last_input_ms=(record['send_ns']-inp)/1e6,
                ready_minus_last_sample_ms=(record['ready_ns']-end)/1e6,
                next_preflight_minus_ready_ms=(tm(n+1)-record['ready_ns'])/1e6,
                readback=readback, first_wire_with_opinion=first_delivery,
                reference_turns=ref_turns, read_offered_with_ref=available,
                npz_matches_wire_both=True, original=describe(first), side=describe(side_frames[0]),
                main=frames, sampled_box=physical(nearest,19), sampled_cube=physical(nearest,21),
                opinion=text, cost=record['spent'], wire=record['wire'], response=record['response_sha'])

def frame_handoff(c, by, wire, rows):
    """Compare archived arrays to actual messages, not the actor's frame score."""
    folder=SRC/c['tag']
    manifest={v.split(None,1)[1]:v.split()[0] for v in (folder/'originals.sha256').read_text().splitlines()}
    def extra(file):
        raw=file.read_bytes()
        assert sha256(raw).hexdigest()==manifest[c['run']+'/'+str(file.relative_to(folder))]
        return raw
    assert not [s for s in manifest if '/r06-opinion/' in s and s.endswith(('.wire','.response'))]
    begin,ev,end=[one(by(k)) for k in ('watch_start','watch_result','watch_return')]
    assert begin['call_id']==ev['call_id']==end['call_id'] and ev['projected']
    assert begin['task']==ev['task']==one(by('current_user_task'))['id']
    assert one(by('current_user_task'))['task']==(SRC/'c3470947/draft_task.txt').read_text().strip()
    row=one(x for x in rows if x['call']==ev['call_id'])
    receipt=one(r for r in by('receipt') if r['call_id']==row['call'])
    n=row['turn']
    step=ev['step']
    assert row['action']=='close' and begin['start_step']==row['from_step']<step<=row['to_step']
    following=rows[rows.index(row)+1]
    clock=list(map(json.loads,c['content'][c['run']+'/clock.jsonl'].splitlines()))
    window=[r for r in clock if row['from_step']<r['step']<=row['to_step']]
    inputs=[r for r in window if r['kind']=='input']
    assert len(inputs)==row['to_step']-row['from_step']
    sample=one(r for r in window if r['kind']=='sample' and r['step']==step)
    pub=one(r for r in window if r['kind']=='publish' and r['step']==step)
    change=one(r for r in clock if r['kind']=='renderer_change_after_sample')
    assert begin['started_ns']<=change['ns']<=ev['capture_ns']<=sample['ns']<=pub['ns']
    assert pub['ns']<=ev['received_ns']<=ev['ready_ns']<=ev['wall_ns']
    assert pub['ns']<=receipt['wall_ns']<=end['returned_ns']<=ev['wall_ns']<=by('preflight')[n]['wall_ns']
    feed=list(map(json.loads,extra(folder/'r06-opinion/feed.jsonl').splitlines()))
    src=one(e['source'] for e in feed if e['kind']=='queued' and e['source']['step']==step)
    assert src['run']==c['run'] and src['evidence']==ev['evidence'] and src['capture_ns']==ev['capture_ns']
    assert src['sim_s']==pub['sim']==sample['sim']
    files=sorted(folder.glob('r05-frame-*.npz'))
    frames={int(f.stem.split('-')[-1]):extra(f) for f in files}
    assert 'sha256:'+sha256(frames[step]).hexdigest()==ev['evidence']
    photos=[]
    for t,w in wire.items():
        for m in w['messages']:
            if m.get('role')!='user' or not isinstance(m['content'],list):continue
            label=m['content'][0].get('text','')
            if label.startswith('Historical dual image during this command'):
                assert ev['evidence'] in label and ('step %d,'%step) in label
                photos.append((t,m))
    assert photos[0][0]==n+1 and all(m==photos[0][1] for t,m in photos)
    picture=photos[0][1]
    pair=list(images(picture))
    assert len(pair)==2
    with np.load(BytesIO(frames[step]),allow_pickle=False) as a:
        assert a['time']==src['sim_s'] and a['capture_ns']==ev['capture_ns'] and a['step']==step
        for k,v in json.loads(picture['content'][0]['text'].split('permission. ')[1]).items():
            assert np.array_equal(a[k],v)
        for k,v in src['state'].items():assert np.array_equal(a[k],v)
        for k,v in zip(('agentview','robot0_eye_in_hand'),pair):assert np.array_equal(a[k],v)
    first=next(im for m in wire[1]['messages'] for im in images(m))
    r,g,b=first.astype(int).transpose(2,0,1)
    blue=(b>r+50)&(b>g+50)
    rr,gg,bb=pair[0].astype(int).transpose(2,0,1)
    assert first.shape==pair[0].shape and blue.any()
    visible=one(json.loads(m['content']) for m in wire[n+1]['messages'] if m.get('tool_call_id')==row['call'])
    assert visible['execution']==row['id'] and visible['steps']==row['to_step']
    assert visible['body']['contact_checks']==receipt['result']['body']['contact_checks']
    samples=[physical(p,19) for p in c['points'] if p['key'][0]==row['id']]
    at=one(v for v in samples if v['t']==sample['sim'])
    ready=ev['ready_ns']
    anchors=dict(last_input=inputs[-1]['ns'],last_sample=max(e['ns'] for e in window if e['kind']=='sample'),
                 return_ns=end['returned_ns'])
    delta={k:(ready-v)/1e6 for k,v in anchors.items()}
    first_input=one(e for e in clock if e['step']==following['from_step']+1 and e['kind']=='input')
    assert by('delivery')[n]['wall_ns']<first_input['ns'] and following['turn']>n
    moves=one(t['function']['description'] for t in wire[following['turn']]['tools'] if t['function']['name']=='move')
    before=wire[following['turn']]['messages']
    return dict(mode=begin['mode'],sample=step,source=src,change=change,close=row['id'],return_step=row['to_step'],
        projected_turns=[t for t,_ in photos],first_turn=n+1,frame_files=list(frames),
        initial_blue_pixels=int(blue.sum()),later_red_in_initial_blue=int((blue&(rr>gg)&(rr>bb)).sum()),
        exact_pair_rgb=[sha256(im.tobytes()).hexdigest() for im in pair],
        at_frame=at,at_end=samples[-1],received_checks=visible['body']['contact_checks'],
        first_contact_minus_frame_ms=1000*(next(s['t'] for s in samples if s['any'])-at['t']),
        ready_minus_ms=delta,next_input_after_return_ms=(first_input['ns']-end['returned_ns'])/1e6,
        next_execution=following['id'],next_action_turn=following['turn'],move_description=moves,
        next_has_task=any(supplied(m,one(by('current_user_task'))['task']) for m in before),
        completion_tokens=sum(json.loads(c['content'][c['run']+f'/{t}.response'])['usage']['completion_tokens'] for t in wire))


def audit(number):
    tag='R06S%03d'%number
    c=load(tag)
    log,ops,points=c['log'],c['ops'],c['points']
    def by(kind):return [r for r in log if r['kind']==kind]
    def raw(name):return c['content'][c['run']+'/'+name]
    assert [int(r['id'].split('/')[-1]) for r in log]==list(range(1,len(log)+1))
    pairing=independent(log,ops)
    assert not pairing['problems'],pairing
    assert [o['receipt']['execution'] for o in ops[1:]]==[r['execution'] for r in by('dispatch')]
    assert len(by('preflight'))==len(by('delivery'))==len(by('charge'))
    calls,wire,turns={}, {}, []
    spent=0
    for n,(pre,delivery,charge) in enumerate(zip(by('preflight'),by('delivery'),by('charge')),1):
        data=raw(f'{n}.wire')
        assert sha256(data).hexdigest()==pre['wire']==delivery['wire'] and n==pre['turn']==charge['turn']
        assert delivery['accepted_response'] and pre['wall_ns']<=delivery['wall_ns']
        wire[n]=json.loads(data)
        answer=json.loads(raw(f'{n}.response'))
        use=answer['usage']
        assert use['prompt_tokens']+use['completion_tokens']==use['total_tokens']
        spent+=use['total_tokens']
        assert spent==charge['spent']
        msg=answer['choices'][0]['message']
        tools=msg.get('tool_calls') or []
        names=[t['function']['name'] for t in wire[n].get('tools',[])]
        for tool in tools:
            assert tool['id'] not in calls
            calls[tool['id']]=(n,tool['function'])
        turns.append(dict(turn=n,wire=pre['wire'],cost=use['total_tokens'],
            memory='query_memory' in names,tools=[t['function']['name'] for t in tools],
            out_of_set=[t['function']['name'] for t in tools if t['function']['name'] not in names],
            requested=[t['function'] for t in tools if t['function']['name'] in
                       ('save_asset','read_review','gripper','move','execute_plan','preview_move')],
            public=msg.get('content')))
    assert all(x['text']==turns[x['turn']-1]['public'] for x in by('answer'))
    idx={r['id']:i for i,r in enumerate(log)}
    rows=[]
    chunks=[]
    pos=0
    for opnum,op in enumerate(ops):
        rec=op['receipt']
        key=rec['execution']
        chunk=points[pos:pos+len(op['samples'])]
        chunks.append(chunk)
        pos+=len(chunk)
        assert len(chunk)==rec['steps']*25+1 and chunk[-1]['terminal']
        for p,s in zip(chunk,op['samples']):
            assert p['key'][0]==key and p['index']==s[:2] and p['time']==s[2]
        if not opnum:continue
        ex=log[idx[key]]
        auth=one(r for r in by('authorized') if r['decision']==ex['decision'])
        decision=log[idx[ex['decision']]]
        assert idx[decision['id']]<idx[auth['id']]<idx[key]<idx[by('dispatch')[opnum-1]['id']]
        intent=decision['intent']
        call=intent['call_id']
        n,fn=calls[call]
        asked=one(r for r in by('g2_intent') if r['cid']==call)
        assert asked['source']=='self' and decision['source']=='self'
        assert fn['name']==asked['tool'] and json.loads(fn['arguments'])==asked['args']
        if fn['name']=='execute_plan':
            saved=one(r for r in by('workspace_plan') if r['record']['ref']==asked['args']['ref'])
            assert idx[saved['id']]<idx[asked['id']]<idx[decision['id']]
            assert saved['record']['state']==intent['state_id']
            assert saved['record']['args']==intent['args'] and intent['name']=='move'
            assert saved['record']['prediction']['target']['xyz']==op['cmd']['xyz']
        else:
            assert fn['name']==intent['name'] and asked['args']==intent['args']
        result=one(r['result'] for r in by('receipt') if r['call_id']==call)
        first=next((p for p in chunk if p['error']),None)
        if first is not None:
            assert rec['first']['sample']==first['index']
        rows.append(dict(id=key,op=opnum,turn=n,action=op['action'],call=call,
            request=fn,cmd=op['cmd'],from_step=op['start'],to_step=op['end'],
            receipt=rec,status=result['status'],problem=first,
            box=span(chunk,19),cube=span(chunk,21)))
    assert pos==len(points)
    goals=by('current_user_task')+by('research_followup')
    assert log[-1]['kind']=='end'
    if pairing['raw_unknown']:
        assert pairing['raw_unknown']==[rows[-1]['id']] and log[-1]['locked'] and log[-1]['unknown']
    spans=[]
    for j,task in enumerate(goals):
        a=task.get('after_turn',0)+1
        b=by('answer')[j]['turn']
        assert a<=b and any(supplied(m,task['id']) for m in wire[a]['messages'])
        opids=[r['op'] for r in rows if a<=r['turn']<=b and r['receipt']['status']!='unknown']
        if not opids:continue
        seq=[chunks[opids[0]-1][-1]]
        releases=[]
        for k in opids:
            seq.extend(chunks[k])
            if ops[k]['action']=='release':
                follow=next((i for i in opids if i>k and ops[i]['action']=='close'),opids[-1]+1)
                for withdrawal in sorted({min(k+1,follow-1),follow-1}):
                    window=seq+[p for i in opids if k<i<=withdrawal for p in chunks[i]]
                    releases.append(dict(release=k,last=withdrawal,
                        after_release_tcp_mm=1000*math.dist(chunks[k][-1]['tcp'],chunks[withdrawal][-1]['tcp']),
                        box=span(window,19),cube=span(window,21)))
        spans.append(dict(goal=task,turns=[a,b],first=opids[0],last=opids[-1],
            box=span(seq,19),cube=span(seq,21),releases=releases))
    assets=[]
    if c['run']+'/task-assets.jsonl' in c['content']:
        for v in map(json.loads,raw('task-assets.jsonl').splitlines()):
            cid=v['provenance']['call_id']
            n,fn=calls[cid]
            assert fn['name']=='save_asset' and json.loads(fn['arguments'])['value']==v['value']
            assert one(r['result'] for r in by('asset_result') if r['call_id']==cid)['saved']==v
            assets.append(dict(turn=n,**v))
    handoff=bool(by('watch_start') and one(by('watch_start'))['mode'].startswith('frame-'))
    review=signal(c,by,wire,calls,rows) if by('watch_start') and not handoff else None
    attempts=[]
    for cid,(n,fn) in calls.items():
        if fn['name']!='save_asset':continue
        intent=one(i for i in by('g2_intent') if i['cid']==cid) if any(i['cid']==cid for i in by('g2_intent')) else None
        result=next((r['result'] for r in by('receipt') if r['call_id']==cid),None)
        delivery=[(t,json.loads(m['content'])) for t,w in wire.items() for m in w['messages']
                  if m.get('role')=='tool' and m.get('tool_call_id')==cid]
        stored=[r for r in by('asset_result') if r['call_id']==cid and r['result'].get('saved')]
        attempt=dict(turn=n,call=cid,requested=json.loads(fn['arguments']),tools=turns[n-1]['tools'],
                     parsed=intent['tool'] if intent else None,stored=bool(stored),
                     first_reply_wire=delivery[0][0] if delivery else None)
        if intent and intent['tool']=='invalid_batch':
            assert not stored and result['status']=='not_started' and result['components']==[]
            assert not any(r['turn']==n for r in rows)
            assert delivery and delivery[0][1]['status']==result['status']
            assert delivery[0][1]['output']['error']==result['output']['error']
            attempt.update(status=result['status'],reason=result['output']['error'],body_dispatches=0)
        attempts.append(attempt)
    succession=None
    if number==31:
        import xml.etree.ElementTree as ET
        bodies=list(ET.fromstring(raw('actual.xml')).find('worldbody').iter('body'))
        geometry={}
        for body,size in [(19,[.039,.0245,.026]),(21,[.025,.025,.025])]:
            item=bodies[body-1]
            geom=item.find('geom')
            assert geom.get('type')=='box' and list(map(float,geom.get('size').split()))==size
            geometry[body]=dict(name=item.get('name'),size=size,rgba=geom.get('rgba'))
        assert json.loads(raw('re_window.json'))['signal']=='cue'
        inputs=[(SRC/'df91ab93'/f).read_text().strip() for f in ('draft_task.txt','next_cube.txt')]
        assert [g['task'] for g in goals]==inputs and len(spans)==len(by('answer'))==2
        one_a,two_a=by('answer')
        split=goals[1]['after_turn']
        assert split==one_a['turn'] and idx[one_a['id']]<idx[goals[1]['id']]<idx[by('preflight')[split]['id']]
        assert two_a['turn']==len(turns)
        present=[t for t,w in wire.items() if any(supplied(m,inputs[1]) for m in w['messages'])]
        assert min(present)==split+1
        assert not any('Now pick up the cube that served as the signal' in str(w) for t,w in wire.items() if t<=split)
        left,right=spans
        assert left['last']+1==right['first'] and right['last']==len(ops)-1
        assert not log[-1]['unknown'] and not log[-1]['locked']
        assert all(a['end']==b['start'] for a,b in zip(ops,ops[1:]))
        edge=chunks[left['last']][-1],chunks[right['first']][0]
        assert edge[0]['time']==edge[1]['time']
        assert all(edge[0]['objects'][str(k)]['xyz']==edge[1]['objects'][str(k)]['xyz'] for k in (19,21))
        assert [a['turn'] for a in attempts]==[4,15] and not assets and not by('asset_result')
        for a in attempts:
            n=a['turn']
            assert a['status']=='not_started' and a['first_reply_wire']==n+1
            q=one(f for i,f in calls.values() if i==n and f['name']=='execute_plan')
            moved=one(r for r in rows if r['turn']==n+1)
            assert moved['request']['name']=='execute_plan'
            assert json.loads(q['arguments'])==json.loads(moved['request']['arguments'])
            a.update(executed_separately=moved['id'],ref=json.loads(q['arguments'])['ref'])
            a['snapshot']=one(k for k,v in review['main'].items() if v['first_wire']<n and k in a['requested']['value'])
        succession=dict(geometry=geometry,second_task_wires=present,split=split,step=ops[left['last']]['end'],
            time_s=edge[0]['time'],no_intervening_dispatch=True,continuous_body_positions=True,
            tcp_gap_mm=math.dist(edge[0]['tcp'],edge[1]['tcp'])*1000,
            generated=sum(json.loads(raw(f'{i}.response'))['usage']['completion_tokens'] for i in wire),
            task_tokens=[sum(t['cost'] for t in phase) for phase in (turns[:split],turns[split:])])
    report=dict(frame=frame_handoff(c,by,wire,rows) if handoff else None,note_attempts=attempts,succession=succession,run=c['run'],tag=tag,identity=c['integrity'],ledger=len(log),pairing=pairing,
        main_cost=spent,turns=turns,control_steps=ops[-1]['end'],physics_samples=pos,rows=rows,
        end=log[-1],spans=spans,assets=assets,opinion=review,reads=len(by('review_read')),
        memory_calls=sum(r['tools'].count('query_memory') for r in turns))
    (OUT/(tag+'.json')).write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=1))
    print(tag,len(turns),spent,len(rows),log[-1]['unknown'],
          [round(s['box']['net_y_mm'],2) for s in spans],flush=True)


if __name__=='__main__':
    failed=[]
    for n in sys.argv[1:]:
        try:audit(int(n))
        except Exception:
            import traceback
            print('failure',n,flush=True)
            traceback.print_exc()
            failed.append(n)
    if failed:raise SystemExit('incomplete: '+','.join(failed))
