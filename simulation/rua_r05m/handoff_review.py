"""Verify Scientist handoffs from original bytes, separate task and receipt clocks."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from math import dist
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile


def digest(data):
    return sha256(data).hexdigest()


def decode(path, expected):
    assert digest(path.read_bytes()) == expected
    blobs = {}
    with tarfile.open(path, 'r|xz') as tar:
        for member in tar:
            key = PurePosixPath(member.name)
            assert not key.is_absolute() and '..' not in key.parts
            if member.isdir():
                continue
            assert member.isfile() and key not in blobs
            blobs[key] = tar.extractfile(member).read()
    for manifest in sorted(k for k in blobs if k.name == 'files.json'):
        base = manifest.parent
        files, omitted = {}, {}
        for name, signature in json.loads(blobs[manifest]).items():
            key = base / name
            assert key.is_relative_to(base) and '..' not in key.parts
            if key in blobs:
                raw = blobs[key]
            elif key.with_name(key.name+'.refs') in blobs:
                raw = re.sub(rb'@R02PNG([0-9a-f]{64})@',
                    lambda m: blobs[base.parent/(m[1].decode()+'.b64')],
                    blobs[key.with_name(key.name+'.refs')])
            elif key.with_name(key.name+'.gz') in blobs:
                raw = gzip.decompress(blobs[key.with_name(key.name+'.gz')])
            else:
                omitted[name] = signature
                continue
            assert digest(raw) == signature, name
            files[name] = raw
        yield base.name, files, omitted


def one(rows):
    x, = rows
    return x


def window(rows, key):
    # Body sides refer only to this Panda adapter's reported ids.
    def opposed(r):
        return {0 if a in (14,15) else 1 for a,b,ok in r['fingers']
                if ok and a in (14,15,16,17) and str(b)==key} == {0,1}
    def pos(r):
        return r['objects'][key]['xyz']
    def free(r):
        return opposed(r) and not r['objects'][key]['links']
    def supported(r):
        return 1 in r['objects'][key]['links'] and not any(str(b)==key for _,b,_ in r['fingers'])
    a, b = rows[0], rows[-1]
    rising = [r for r in rows if free(r)]
    high = next((r for r in rising if pos(r)[2]-pos(a)[2] > .03), None)
    i = len(rows)
    while i and supported(rows[i-1]):
        i -= 1
    tail = rows[i:]
    return dict(initial_s=a['time'], final_s=b['time'], initial_xyz_m=pos(a), final_xyz_m=pos(b),
        net_xyz_m=[x-y for x,y in zip(pos(b),pos(a))],
        opposed_free_max_rise_m=max((pos(r)[2]-pos(a)[2] for r in rising), default=None),
        first_high_s=high['time'] if high else None,
        final_y_minus_first_high_m=pos(b)[1]-pos(high)[1] if high else None,
        most_negative_high_y_delta_m=min((pos(r)[1]-pos(high)[1] for r in rising
            if high and r['time']>=high['time']),default=None),
        terminal_free_opposed=free(b), final_support_links=b['objects'][key]['links'],
        support_without_fingers_s=b['time']-tail[0]['time'] if tail else None,
        tail_max_distance_from_first_m=max((dist(pos(r),pos(tail[0])) for r in tail),default=None),
        tcp_tail_displacement_m=dist(tail[0]['tcp'],b['tcp']) if tail else None,
        final_tcp_target_distance_m=dist(b['tcp'],pos(b)))


def review(run, files, omitted):
    def lines(name):
        return list(map(json.loads, files[name].splitlines()))
    ledger = lines(one(k for k in files if re.fullmatch('[0-9a-f]{32}.jsonl',k)))
    by_id = {r['id']:r for r in ledger}
    assert len(by_id)==len(ledger)
    def kind(k):
        return [e for e in ledger if e['kind']==k]
    config=one(kind('r05_config'))
    task=one(kind('current_user_task'))['task']
    follow=one(kind('research_followup'))
    assert task==config['task'] and ledger[-1]['kind']=='end'
    states={(b['time'],b['steps']) for e in kind('receipt')
            if (b:=e['result'].get('body',{})) and b.get('id')==follow['state_id']}
    boundary,step=one(states)
    intents, results={}, {}
    premature=[]
    for i,e in enumerate(ledger):
        k=e['kind']
        if k=='g2_intent':
            assert e['cid'] not in intents
            intents[e['cid']]=e
        elif k=='g2_result':
            assert e['cid'] in intents and e['cid'] not in results
            results[e['cid']]=e
        elif k=='answer' and intents.keys()-results.keys():
            premature.append(e['turn'])
    pending=[e for cid,e in intents.items() if cid not in results]
    n=len(kind('charge'))
    assert len(kind('delivery'))==len(kind('preflight'))==n
    assert {f for f in files if f.endswith(('.wire','.response'))}=={
        f'{i}.{suffix}' for i in range(1,n+1) for suffix in ('wire','response')}
    spent=Counter()
    missing_task, projected, turns, saw_unknown = [], [], {}, []
    for i,(check,delivery,charge) in enumerate(zip(kind('preflight'),kind('delivery'),kind('charge')),1):
        raw=files[f'{i}.wire']
        assert check['wire']==delivery['wire']==digest(raw)
        assert check['turn']==charge['turn']==i and delivery['accepted_response']
        assert check['spent']==spent['total_tokens']
        q=json.loads(raw)
        r=json.loads(files[f'{i}.response'])
        for key in ('total_tokens','prompt_tokens','completion_tokens'):
            spent[key]+=r['usage'][key]
        assert spent['total_tokens']==charge['spent']==spent['prompt_tokens']+spent['completion_tokens']
        if not any(m['role']=='user' and m['content']==(task if i<=follow['after_turn'] else follow['task'])
                   for m in q['messages']):
            missing_task.append(i)
        if b'Historical reads on this capture only.' in raw:
            projected.append(i)
        if any(m.get('role')=='tool' and 'unknown' in str(m['content'])
               and m.get('tool_call_id') in {z['call_id'] for z in kind('receipt')
                   if z['result'].get('status')=='unknown'} for m in q['messages']):
            saw_unknown.append(i)
        for call in r['choices'][0]['message'].get('tool_calls') or []:
            assert call['id'] not in turns
            turns[call['id']]=(i,call['function'])
    samples=lines('evaluation/a11.jsonl')
    assert all(x['time']<=y['time']+1e-10 for x,y in zip(samples,samples[1:]))
    scan=[r for r in samples if not r['terminal']]
    assert len(scan)%25==0 and all(abs(x['time']-.002*i)<1e-8 for i,x in enumerate(scan))
    settled=next(r for r in reversed(samples) if r['key'][0]=='init')
    w1=[r for r in samples if settled['time']-1e-9<=r['time']<=boundary+1e-9]
    w2=[r for r in samples if r['time']>=boundary-1e-9]
    assert abs(w1[-1]['time']-boundary)<1e-9 and abs(w2[0]['time']-boundary)<1e-9
    control=lines('control/audit.jsonl')
    assert control[-1]['end']*25==len(scan)
    last=control[-1]['receipt']
    outcome=dict(run=run, configuration=config, verified_files=len(files), missing=omitted,
        requests=n, usage=dict(spent), first_task=task, followup=follow,
        boundary_s=boundary, boundary_step=step, exact_user_task_absent_turns=missing_task,
        point_projection_events=len(kind('surface_projection')), sheet_marker_wires=projected,
        native_intents=len(intents),native_results=len(results),pending=pending,
        answers_with_pending_calls=premature,
        answers=[dict(turn=e['turn'], text=e['text']) for e in kind('answer')],
        cleanup=ledger[-1], process_exit=None, pre_scans=len(scan), last_receipt=last,
        first_19=window(w1,'19'),second_21=window(w2,'21'), unknown_visible_turns=saw_unknown)
    for e in pending:
        turn,fn=turns[e['cid']]
        assert fn['name']==e['tool'] and json.loads(fn['arguments'])==e['args']
        outcome['pending_turn']=turn
    if last['status']=='unknown':
        ex=by_id[last['execution']]
        decision=by_id[ex['decision']]
        auth=one(e for e in kind('authorized') if e['decision']==decision['id'])
        cmd=one(e for e in kind('dispatch') if e['execution']==ex['id'])
        turn,fn=turns[decision['intent']['call_id']]
        assert fn['name']==decision['intent']['name']
        assert json.loads(fn['arguments'])==decision['intent']['args']
        assert decision['intent']['args']['xyz_m']==auth['target']['xyz']==cmd['cmd']['xyz']
        hit=one(r for r in scan if r['key'][0]==ex['id'] and r['index']==last['first']['sample'])
        witness=[pair for pair in hit['pairs'] if set(pair[2:4])=={19,21}]
        earlier=[r for r in w2 if r['time']<hit['time']-1e-10]
        assert witness and not any(set(pair[2:4])=={19,21} for r in earlier for pair in r['pairs'])
        before=auth['before']['eef']
        target=cmd['cmd']['xyz']
        outcome['interruption']=dict(execution=ex['id'],turn=turn,call=fn,
            before_eef=before,authorized_goal=target,nominal_delta=[x-y for x,y in zip(target,before)],
            first_contact_time_s=hit['time'],world_pairs=witness,
            pre_hit=window(earlier,'21'),unverified_ack=kind('unverified_ack'),
            later_dispatches=[z['id'] for z in ledger[ledger.index(cmd)+1:] if z['kind']=='dispatch'])
    return outcome


def main():
    archive=Path(sys.argv[1])
    output=Path(os.environ['R04_OUTPUT'])
    summary={}
    for run,files,omitted in decode(archive,sys.argv[2]):
        x=review(run,files,omitted)
        summary[run]=x
        print(run,x['verified_files'],len(omitted),x['requests'],x['usage'],flush=True)
    report=dict(archive_sha256=sys.argv[2],runs=summary,model_calls=0,integrations=0,
        scope='Reported body ids and physical samples only. No compiled XML re-binding or absent raw loads, '
              'no physical stop or lasting hold inference. Original task history and scores unchanged.')
    (output/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
