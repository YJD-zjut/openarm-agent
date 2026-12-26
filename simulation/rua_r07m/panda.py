"""Monitor's offline R07-A reconstruction from original bytes, no other grader.

The RGB-D diagnostic uses object geometry only AFTER the trial. It must never
provide the signal, identity or timing of the intervention to an acting model.
"""
from base64 import b64decode
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import sys
import tarfile
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation


FROZEN = '1ef33418664f3084b945f44e80e4a0b4dba40a35'
MODES = {'R07S001':'latest-live','R07S002':'latest-after','R07S003':'latest-during'}
CAMERAS = ('agentview', 'robot0_eye_in_hand')


def sha(raw):
    return sha256(raw).hexdigest()


def one(items):
    item, = items
    return item


def suffix(e):
    return int(e.rsplit('/',1)[1])


def read_subset(root):
    subset = root/'subset.tar.xz'
    index = {s.split()[1]:s.split()[0] for s in (root/'originals.sha256').read_text().splitlines()}
    data = {}
    digest = sha(subset.read_bytes())
    assert (root/'subset.sha256').read_text().split()[0]==digest
    with tarfile.open(subset,'r|xz') as tar:
        for m in tar:
            if m.isdir():
                continue
            assert m.isfile() and m.name in index and m.name not in data
            b = tar.extractfile(m).read()
            assert sha(b)==index[m.name],m.name
            data[m.name]=b
    run, = {k.split('/')[0] for k in data if re.fullmatch(r'[a-f0-9]{32}/[a-f0-9]{32}\.jsonl',k)}
    assert all(k in data for k in index if k.endswith(('.wire','.response')) or '/r05-frame-' in k)
    return run,data,dict(count=len(data),originals=len(index),subset_sha256=digest,
                         index_sha256=sha((root/'originals.sha256').read_bytes()),missing=sorted(index.keys()-data.keys()))


def mm(x):
    return round(1000*x,6)


def actual_physics(raw,ops,clock):
    # Check object identity via actual XML hierarchy and collision shape,
    # not stale grocery names inherited from another fixture.
    bodies = list(ET.fromstring(raw['actual.xml']).find('worldbody').iter('body'))
    for num,size in [(19,[.039,.0245,.026]),(21,[.025]*3)]:
        geom = bodies[num-1].find('geom')
        assert geom.get('type')=='box' and [float(x) for x in geom.get('size').split()]==size
    samples = list(map(json.loads,raw['evaluation/a11.jsonl'].splitlines()))
    step_id = 0
    q = 0
    terminal = {}
    collisions = []
    summaries = {}
    for op in ops:
        rec = op['receipt']
        key = rec['execution']
        assert op['start']==step_id and op['end']==step_id+rec['steps']
        assert op['width']==25 and op['scans']==25*rec['steps']
        assert len(op['samples'])==op['scans']+1 and not op['errors'] and not op['late']
        first = q
        for i, packet in enumerate(op['samples']):
            row = samples[q]
            q += 1
            end = (i==op['scans'])
            index = [rec['steps'],26] if end else [i//25+1,i%25+1]
            assert row['key']==[key,op['revision']] and row['index']==index==packet[:2]
            assert row['terminal']==end and abs(row['time']-(step_id*.05+i*.002))<1.e-8
            assert row['time']==packet[2] and row['fingers']==packet[3]
            if end:
                terminal[op['end']]=row
            if rec['first'] and (index==rec['first']['sample'] or end):
                hits = [v for v in row['pairs'] if set(v[2:4]) & {14,15,16,17} and 19 in v[2:4]]
                collisions.append(dict(execution=key,terminal=end,index=index,t=row['time'],
                    fingers=row['fingers'],contacts=[dict(geoms=v[:2],bodies=v[2:4],
                    distance_mm=mm(v[4]),position=v[5]) for v in hits],
                    tcp=row['tcp'],object=row['objects']['19']['xyz']))
        step_id = op['end']
        segment = samples[first:q]
        summaries[key] = dict(action=op['action'],start=op['start'],end=op['end'],scans=op['scans'],
            status=rec['status'],reason=op['error'],first=rec['first'],confirmed_stop=rec['stop_confirmed'],
            opposed_samples=sum(opposed(r) for r in segment), finger_rows=sum(bool(r['fingers']) for r in segment),
            first_finger=next((r['index'] for r in segment if r['fingers']),None),
            tcp_start=segment[0]['tcp'],tcp_end=segment[-1]['tcp'],
            object_start=segment[0]['objects']['19']['xyz'],object_end=segment[-1]['objects']['19']['xyz'])
    assert q==len(samples) and ops[0]['action']=='reset'
    start = ops[0]['end']
    inputs = [c['step'] for c in clock if c['kind']=='input']
    assert inputs == list(range(start+1,step_id+1))
    # The start is the measured terminal of reset, not the lift or its peak.
    trace = samples[25*start:]
    assert trace[0]==terminal[start]
    obj = lambda r:r['objects']['19']
    pos = lambda r:obj(r)['xyz']
    begins,ends = pos(trace[0]),pos(trace[-1])
    free = [r for r in trace if opposed(r) and not obj(r)['links'] and obj(r)['clearance']>0]
    tail = []
    for r in reversed(trace):
        if set(obj(r)['links'])!={1} or any(f[1]==19 for f in r['fingers']):
            break
        tail.append(r)
    neighbor = lambda r:r['objects']['21']['xyz']
    assert all(r['time']>=0 for r in trace)
    return dict(steps=step_id,reset_steps=start,inputs=len(inputs),integrator_scans=q-len(ops),segment_checks=len(ops),
        start=begins, end=ends, net_y_mm=mm(ends[1]-begins[1]),
        max_clearance_mm=mm(max(obj(r)['clearance'] for r in free)) if free else None,
        opposed_off_table_n=len(free),
        max_raise_mm=mm(max(pos(r)[2] for r in free)-begins[2]) if free else None,
        neighbor_max_shift_m=max(math.dist(neighbor(trace[0]),neighbor(r)) for r in trace),
        tail_s=round(tail[0]['time']-tail[-1]['time'],6) if tail else 0,
        tail_max_drift_mm=mm(max(math.dist(pos(r),ends) for r in tail)) if tail else None,
        withdraw_mm=mm(math.dist(tail[-1]['tcp'],tail[0]['tcp'])) if tail and free and
            tail[-1]['time']>free[-1]['time'] and max(pos(r)[2] for r in free)-begins[2]>.03 else None,
        contacts=collisions, operations=summaries), neighbor(trace[0])


def opposed(row):
    return {int(body>=16) for body,ob,ok in row['fingers'] if ob==19 and ok and 14<=body<=17}=={0,1}


def signal(frame,center):
    """Post-hoc, body 21 at its measured position, no colour-based ROI.
    Keep central 7x7 along with depth-constrained samples, no success rule.
    Cube does not appreciably move in these three archives.
    """
    cam = 'agentview'
    K,T,z,rgb = (frame[cam+s] for s in ('_K','_T','_z',''))
    xyz = (np.linalg.inv(T) @ np.r_[center,1.])[:3]
    uv = (K @ xyz)[:2]/xyz[2]
    u,v = np.rint(uv).astype(int)
    assert xyz[2]>0 and 3<=u<rgb.shape[1]-3 and 3<=v<rgb.shape[0]-3
    tile = rgb[v-3:v+4,u-3:u+4]
    depth = z[v-3:v+4,u-3:u+4]
    # Any surface of the .05 m cube must be within its circumsphere.
    # Necessary only. A coincident occluder is still possible.
    delta = np.abs(depth-xyz[2])
    assert np.isfinite(depth).all()
    return dict(uv=uv.tolist(),median_rgb=np.median(tile,axis=(0,1)).tolist(),
        center_rgb=rgb[v,u].tolist(),median_depth=float(np.median(depth)),center_z=float(xyz[2]),
        max_depth_delta=float(np.max(delta)),within_sphere_n=int(np.count_nonzero(delta<=math.sqrt(3)*.025)))


def frames(raw,clock,center):
    sources = {}
    for event in clock:
        if event['kind']!='publish':
            continue
        n = event['step']
        packet = raw[f'r05-frame-{n}.npz']
        sample = one(e for e in clock if e['step']==n and e['kind']=='sample')
        inp = one(e for e in clock if e['step']==n and e['kind']=='input')
        with np.load(BytesIO(packet),allow_pickle=False) as f:
            assert int(f['step'])==n and float(f['time'])==event['sim']==sample['sim']
            stamp = int(f['capture_ns'])
            assert inp['ns']<=stamp<=sample['ns']<=event['ns']
            assert sample['eef']==f['eef'].tolist() and sample['jaw']==f['jaw'].tolist()
            assert n not in sources
            sources[n] = dict(evidence='sha256:'+sha(packet), image_sha256=[sha(f[c].tobytes()) for c in CAMERAS],
                input_ns=inp['ns'], capture_field_ns=stamp,publish_ns=event['ns'],sim_s=event['sim'],
                state={k:f[k].tolist() for k in ('time','eef','quat','velocity','jaw')},
                check=signal(f,center),main_turns=[],side=[])
    assert len(sources)==sum(k.startswith('r05-frame-') for k in raw)
    return sources


def match(message,refs):
    content = message.get('content')
    if not isinstance(content,list) or not content:
        return
    text = content[0].get('text','')
    m = re.match(r'Historical dual image during this command, step (\d+), (sha256:[a-f0-9]{64})\. Not a current snapshot or permission\. ',text)
    if not m:
        assert 'Historical dual image during this command' not in text
        return
    n = int(m[1])
    src = refs[n]
    assert message['role']=='user' and m[2]==src['evidence']
    assert json.loads(text[m.end():])==src['state']
    imgs = [p['image_url']['url'] for p in content if p['type']=='image_url']
    assert all(url.startswith('data:image/png;base64,') for url in imgs)
    images = [np.asarray(Image.open(BytesIO(b64decode(url.split(',')[1],validate=True)))) for url in imgs]
    assert [a.shape for a in images]==[(384,384,3)]*2
    assert [sha(a.tobytes()) for a in images]==src['image_sha256']
    return n

def cost(wire, response, expected, effort):
    u = response['usage']
    assert wire['temperature']==0 and wire['model']==response['model']=='qwen4'
    assert wire['reasoning_effort']==effort and not response.get('error')
    assert expected==u['prompt_tokens'] and expected+wire['max_tokens']==32768-8
    assert expected+u['completion_tokens']==u['total_tokens']<=32768-8
    return Counter(requests=1,prompt=expected,generated=u['completion_tokens'],
                   tokens=u['total_tokens'],cached=u['prompt_tokens_details']['cached_tokens'])


def main_wires(raw,events,task,refs):
    pre,charges,deliveries = (events[k] for k in ('preflight','charge','delivery'))
    assert len(pre)==len(charges)==len(deliveries)
    assert {int(k.split('.')[0]) for k in raw if re.fullmatch(r'\d+\.wire',k)}==set(range(1,len(pre)+1))
    n = Counter()
    calls,turns,receipts = {},{},{}
    for i,(p,c,d) in enumerate(zip(pre,charges,deliveries,strict=True),1):
        wb = raw[f'{i}.wire']
        w = json.loads(wb)
        rb = raw[f'{i}.response']
        r = json.loads(rb)
        assert p['wire']==d['wire']==sha(wb) and d['accepted_response'] and c['status']==200
        assert p['turn']==c['turn']==i and p['wall_ns']<=d['wall_ns']<=c['wall_ns']
        assert n['tokens']==p['spent']
        n.update(cost(w,r,p['expected'],'low'))
        assert n['tokens']==c['spent']
        msg = one(r['choices'])['message']
        tools = {t['function']['name']:t['function'] for t in w['tools']}
        observations = []
        images = 0
        receipt_ids = []
        for m in w['messages']:
            content = m.get('content')
            if m['role']=='tool':
                cid = m['tool_call_id']
                assert cid in calls and calls[cid]['turn']<i
                receipts.setdefault(cid, (i,content))
                receipt_ids.append(cid)
            if isinstance(content,list):
                images += sum(1 for t in content if t['type']=='image_url')
                s = match(m,refs)
                if s is not None:
                    observations.append(s)
                    refs[s]['main_turns'].append(i)
        assert p['images']==images and len(w['tools'])==len(tools)
        assert set(d['receipt_ids']) <= set(receipt_ids)
        names=[]
        for call in msg.get('tool_calls') or []:
            f = call['function']
            cid = call['id']
            assert cid not in calls
            names.append(f['name'])
            calls[cid] = dict(tool=f['name'],args=json.loads(f['arguments']),
                presented=f['name'] in tools,turn=i)
        turns[i] = dict(wire=sha(wb),response=sha(rb),preflight_ns=p['wall_ns'],accepted_ns=d['wall_ns'],
            images=images,motion_images=observations, tools=names,offered_tools=len(tools),
            active_goal_present=task['id'].encode() in wb, charged=r['usage']['total_tokens'])
    assert events['answer'][-1]['text']==msg['content']
    return n,turns,calls,receipts


def index(items,field):
    ret = {e[field]:e for e in items}
    assert len(ret)==len(items)
    return ret


def canonical(obj):
    return sha(json.dumps(obj,sort_keys=True,allow_nan=False).encode())


def chain(ev,ops,clock,refs,turns,calls,receipts,measure):
    ins = index([e for e in clock if e['kind']=='input'],'step')
    paced = index([e for e in clock if e['kind']=='pacing_boundary'],'execution')
    dec = index(ev['decision'],'id')
    aut = index(ev['authorized'],'decision')
    exe = index(ev['execution'],'id')
    dis = index(ev['dispatch'],'execution')
    bnd = index(ev['boundary'],'execution')
    windows = index([w for w in ev['latest_window'] if w.get('execution')],'execution')
    replies = index([e['result'] for e in ev['receipt'] if e['result'].get('execution')],'execution')
    assert list(paced)==list(exe)==list(dis)==list(bnd)==list(windows)==list(replies)==[
        row['receipt']['execution'] for row in ops[1:]]
    assert len(aut)==len(exe)
    for row in ops[1:]:
        r = row['receipt']
        key = r['execution']
        bound = bnd[key]['proof']
        x = exe[key]
        a = aut[x['decision']]
        decision = dec[x['decision']]
        intent = decision['intent']
        cid = intent['call_id']
        win = windows[key]
        call = calls[cid]
        assert win['call_id']==cid and call['presented']
        assert a['before']['id']==intent['state_id'] and decision['source']=='self'
        assert bound['execution']==key and bound['revision']==r.get('revision',row['revision'])
        assert dis[key]['cmd']==row['cmd'] and bound['command_hash']==canonical(row['cmd'])
        assert bound['audit_hash']==canonical(row) and bound['steps']==r['steps']
        assert bound['status']==r['status'] and bound['stop_confirmed']==r['stop_confirmed']
        assert a['before']['steps']==paced[key]['step']==row['start']==win['start']
        fb = replies[key]
        effect = fb['physical_feedback']
        assert fb['body']['steps']==fb['steps']==win['end']==row['end']==effect['end_step']
        assert effect['start_step']==row['start'] and effect['actual_steps']==r['steps']
        assert fb['step_scope']['session_total']==fb['steps']
        assert fb['step_scope']['this_dispatch']==fb.get('actual_steps')
        if fb.get('actual_steps') is None:
            assert effect['request']['name'] in ('gripper','lower_until_support')
        else:
            assert fb['actual_steps']==r['steps']
        assert fb['revision']==row['revision']
        prior = turns[call['turn']]
        first = ins[row['start']+1]
        assert prior['accepted_ns']<=win['started_ns']<=a['wall_ns']<=dis[key]['wall_ns']<=paced[key]['ns']
        assert paced[key]['ns']<=first['ns']<=ins[row['end']]['ns']<=bnd[key]['wall_ns']<=win['returned_ns']
        assert win['seen']==sorted(n for n in refs if row['start']<n<=row['end'])
        projection = []
        for st in win['stages']:
            n = st['step']
            src = refs[n]
            assert n in win['seen'] and st['evidence']==src['evidence'] and st['capture_ns']==src['capture_field_ns']
            assert win['started_ns']<=st['capture_ns']<=st['received_ns']<=st['ready_ns']
            src.update(prepared_ns=st['ready_ns'],reader_ns=st['received_ns'])
            projection.append(n)
        if win['projected']:
            assert projection[-1]==win['seen'][-1]
            assert call['turn']+1 in refs[projection[-1]]['main_turns']
        assert win['task']==ev['current_user_task'][0]['id']
        assert cid in receipts
        echo_turn,echo = receipts[cid]
        # The tool may wrap or project a receipt. Check identity on the actual wire.
        assert key in echo,(key,echo_turn,echo[:100])
        assert turns[echo_turn]['preflight_ns']>=win['returned_ns']
        m = measure['operations'][key]
        m.update(step_scope=fb['step_scope'],measured_steps=effect['actual_steps'],
            call_id=cid,turn=call['turn'],tool=call['tool'],arguments=call['args'],
            decision=x['decision'],resolved_intent=intent['name'],authorized_start=a['before']['eef'],
            start_contact=a['before']['contact_checks'],cmd=row['cmd'],first_control=first['step'],
            first_input=first['u'],first_input_ns=first['ns'],last_input_ns=ins[row['end']]['ns'],
            authorized_ns=a['wall_ns'],dispatch_ns=dis[key]['wall_ns'],returned_ns=win['returned_ns'],
            echo_turn=echo_turn,receipt=fb['status'],served=projection,show=win['projected'],
            tail_after_return_ms=round((win['wall_ns']-win['returned_ns'])/1e6,4))
    return windows


def auxiliary(raw,events,task,refs,calls,turns,windows):
    opinion = events['auto_opinion']
    if not opinion:
        assert not any(k.startswith('r07-opinion/') for k in raw)
        return None
    event = one(opinion)
    c = json.loads(raw['r07-opinion/candidate-1.json'])
    init = json.loads(raw['r07-opinion/inflight-1.json'])
    wb,rb = [raw['r07-opinion/1.'+key] for key in ('wire','response')]
    w,r = json.loads(wb), json.loads(rb)
    assert all(c[k]==v for k,v in init.items())
    assert sha(wb)==c['wire'] and sha(rb)==c['response_sha'] and c['http']==200 and c['call'] is None
    assert w['tools']==[] and w['messages'][1]['content']==task['task']
    assert c['task']==event['task']==task['id'] and c['call_id']==event['call_id']
    assert c['source']==event['source']
    step = match(w['messages'][-1],refs)
    window = one(q for q in windows.values() if q['call_id']==event['call_id'])
    assert step==c['source']['step']==window['stages'][0]['step']
    assert c['source']['capture_ns']==refs[step]['capture_field_ns']
    assert c['source']['evidence']==refs[step]['evidence']
    assert refs[step]['prepared_ns']<=event['submitted_ns']<=c['send_ns']<=c['response_ns']<=c['ready_ns']
    assert event['returned_ns']==window['returned_ns']
    if window['mode']=='latest-after':
        assert event['submitted_ns']>=event['returned_ns']
    usage = cost(w,r,c['audit']['expected'],'none')
    assert usage['tokens']==c['spent']
    refs[step]['side'].append(sha(wb))
    ref = event['reference']
    assert ref=='motion-'+sha(event['call_id'].encode())
    text = one(r['choices'])['message']['content']
    assert text
    seen = [n for n in turns if ref.encode() in raw[f'{n}.wire']]
    full = [n for n in turns if text in json.dumps(json.loads(raw[f'{n}.wire']),ensure_ascii=False)]
    taken = [v['turn'] for v in calls.values() if v['tool']=='read_review']
    return dict(step=step,execution=window['execution'],wire=c['wire'],response=c['response_sha'],
        advice=text,cost=usage,offered=event['offered'],reference_turns=seen,exact_text_turns=full,
        read_tool_turns=taken,read_events=len(events['review_read']),submitted_ns=event['submitted_ns'],
        send_before_ns=c['send_ns'],response_ns=c['response_ns'],ready_ns=c['ready_ns'],
        ready_before_return=c['ready_ns']<event['returned_ns'],reference=ref,
        request_bound='Client timing only. Service start and first token unknown.')

def reconstruct(root):
    tag = root.name
    run,all_raw,scope = read_subset(root)
    reg = json.loads(all_raw['g-attempt-'+tag])
    assert reg['code']==FROZEN and reg['worktree_status']=='' and reg['source']=='autonomous'
    assert reg['signal']=='aircue' and reg['scene']=='R05W' and reg['review_mode']==MODES[tag]
    raw = {k.split('/',1)[1]:b for k,b in all_raw.items() if k.startswith(run+'/')}
    data = lambda k:list(map(json.loads,raw[k].splitlines()))
    ledger = data(one(k for k in raw if re.fullmatch(r'[a-f0-9]{32}\.jsonl',k)))
    session = ledger[0]['id'].split('/')[0]
    grouped = defaultdict(list)
    for i,e in enumerate(ledger,1):
        assert e['id']==session+'/'+str(i)
        grouped[e['kind']].append(e)
    task = one(grouped['current_user_task'])
    assert reg['task']==task['task'] and ledger[-1]['kind']=='end'
    out = dict(tag=tag,run=run,session=session,source=FROZEN,subset=scope,mode=reg['review_mode'],
        task=task['id'],task_hash=sha(task['task'].encode()),end=ledger[-1],
        first_ns=min(e['wall_ns'] for e in ledger if e.get('wall_ns')))
    out['wall_s']=(ledger[-1]['wall_ns']-out['first_ns'])/1e9
    clock,ops = data('clock.jsonl'),data('control/audit.jsonl')
    measure,center = actual_physics(raw,ops,clock)
    refs = frames(raw,clock,center)
    print(tag,'physical steps',measure['steps'],'published',len(refs),flush=True)
    costs,turns,calls,echo = main_wires(raw,grouped,task,refs)
    windows = chain(grouped,ops,clock,refs,turns,calls,echo,measure)
    side = auxiliary(raw,grouped,task,refs,calls,turns,windows)
    saved = [dict(turn=calls[e['call_id']]['turn'],result=e['result']) for e in grouped['asset_result']]
    out.update(main=costs,side=side,physical=measure,saved=saved,turns=turns,
        motion_frames=refs,assigned=1,prepared=sum(len(w['stages']) for w in windows.values()),
        delivered_to_main=[i for i,r in refs.items() if r['main_turns']],
        delivered_to_side=[i for i,r in refs.items() if r['side']],
        signal_events=[x for x in clock if x['kind']=='renderer_change_after_sample'],
        sample_count=sum(x['kind']=='sample' for x in clock),
        isolation=[dict(physical_stop=e['physical_stop'],status=e['receipt']['status'],
            contact=e['receipt']['body'].get('contact_checks')) for e in grouped['isolated']],
        answer=one(grouped['answer'])['text'])
    if out['signal_events']:
        change = one(out['signal_events'])
        window = one(w for w in windows.values() if w['start']<change['step']<=w['end'])
        key = window['execution']
        next_op = ops[list(windows).index(key)+2]['receipt']['execution']
        current,successor = [measure['operations'][k] for k in (key,next_op)]
        next_turn = current['turn']+1
        projection = window['stages'][-1]['step']
        assert projection in turns[next_turn]['motion_images']
        # Do not infer optical content from the ordering of capture_ns and change.
        out['handoff'] = dict(execution=key, successor=next_op,
            projected=projection, delivered=turns[next_turn]['motion_images'],
            response_after_return=next_turn,intermediate=[dict(turn=i,tools=turns[i]['tools'],
                text=json.loads(raw[f'{i}.response'])['choices'][0]['message'].get('content'))
                for i in range(next_turn,successor['turn']+1)],
            gap_sim_s=round(one(e for e in clock if e['kind']=='input' and
                e['step']==successor['first_control'])['sim']-current['end']*.05,9),
            return_to_next_control_s=(successor['first_input_ns']-window['returned_ns'])/1e9,
            independent_opportunity_deadline=None)
    if grouped['isolated']:
        isolated = one(grouped['isolated'])
        key = isolated['receipt']['execution']
        row = measure['operations'][key]
        blocked = {}
        for i in range(row['turn'],len(turns)+1):
            wire = json.loads(raw[f'{i}.wire'])
            tools = {q['function']['name']:q['function'] for q in wire['tools']}
            msg = json.loads(raw[f'{i}.response'])['choices'][0]['message']
            blocked[i] = dict(available=sorted(tools),images=turns[i]['motion_images'],
                    response_calls=msg.get('tool_calls'),spoken=msg.get('content'))
            if i==row['turn']:
                assert row['arguments']['frame']=='world'
                assert row['arguments']['xyz_m']==row['cmd']['xyz']==isolated['receipt']['resolved']['xyz']
                blocked[i]['move'] = tools['move']
            else:
                assert not set(tools).intersection(('move','execute_plan','gripper','maintain_pose','follow_plan'))
                pred = json.loads(wire['messages'][-1]['content'])
                if i==row['turn']+1:
                    assert pred['receipt']['execution']==key
                    assert pred['receipt']['status']==isolated['receipt']['status']
                    blocked[i]['past_view'] = tools['past_view']
                    blocked[i]['sensor_history'] = tools['sensor_history']
                else:
                    blocked[i]['tool_response'] = pred
        out['isolation_inputs'] = blocked
    print(tag,scope['count'],costs,'received',len(out['delivered_to_main']),out['delivered_to_side'],flush=True)
    return out


def main(roots):
    out = Path(os.environ['R04_OUTPUT'])
    failures = []
    groups = {}
    for path in roots:
        try:
            group = reconstruct(Path(path))
            groups[group['tag']] = group
            (out/(group['tag']+'.json')).write_text(json.dumps(group,indent=2,ensure_ascii=False,allow_nan=False))
        except Exception:
            import traceback
            traceback.print_exc()
            failures.append(path)
    if failures:
        raise RuntimeError(f'Failed {failures}')
    assert len({e['task_hash'] for e in groups.values()})==1
    total = Counter()
    for row in groups.values():
        total.update(row['main'])
        if row['side']:
            total.update(row['side']['cost'])
    summary = dict(runs={k:v['run'] for k,v in groups.items()},total=total,
        steps=sum(v['physical']['steps'] for v in groups.values()),
        scans=sum(v['physical']['integrator_scans'] for v in groups.values()),
        coverage='Unique existing runs only. No new physical or inference costs.')
    print(summary)
    (out/'summary.json').write_text(json.dumps(summary,indent=2))


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions are required')
    main(sys.argv[1:])
