"""Independent original-record review. No environment step, score import or policy."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np
from .release_sequence import OUT, rows, intervals, geom, sides, table, delta, exchange


def read(path):
    return json.loads(path.read_bytes())


def images(w):
    return [sha256(part['image_url']['url'].encode()).hexdigest() for m in w['messages']
            if isinstance(m.get('content'),list) for part in m['content'] if part['type']=='image_url']


def fixture(root):
    return {f:sha256((root/f).read_bytes()).hexdigest() for f in ('actual.xml','config.json')}


def user(turn):
    text = turn['messages'][1]['content']
    assert text.startswith('Active goal (same ID denotes continuation): ')
    return json.loads(text.split(': ',1)[1].split('\n')[0])


def differences(first, second):
    def specs(w):
        tools=w['tools']
        a={t['function']['name']:t['function'] for t in tools}
        assert len(a)==len(tools)
        return a
    a,b=specs(first),specs(second)
    assert set(a)==set(b)
    return dict(system_same=first['messages'][0]==second['messages'][0],
                task_same=user(first)['task']==user(second)['task'],
                vision_same=images(first)==images(second), images=len(images(second)),
                names_same_order=list(a)==list(b),
                changed_fields={k:sorted(x for x in a[k].keys()|b[k].keys() if a[k].get(x)!=b[k].get(x))
                                for k in a if a[k]!=b[k]},
                config={k:[w[k] for w in (first,second)]for k in
                        ('model','temperature','reasoning_effort','max_tokens')})


def metrics(points,b):
    if not points:return None
    other=21 if b==19 else 19
    def pose(x):return geom(x,b)['xyz']
    def linked(x):return 1 in geom(x,b)['links']
    def free(x):return not geom(x,b)['links'] and len(sides(x,b))==2 and geom(x,b)['clearance']>.03
    def touch(x,k):return any(z==k for _,z,_ in x['fingers'])
    valid=intervals(points,free)
    tail=[]
    for r in reversed(points):
        if touch(r,b) or not linked(r):break
        assert table(r,b)
        tail.append(r)
    end=points[-1]
    opens=[r for r in points if r['action']=='release' and r['terminal']]
    after=[]
    if opens:
        last=opens[-1]
        after=points[next(i for i,p in enumerate(points) if p is last):]
    return dict(start_s=points[0]['time'],end_s=end['time'],samples=len(points),
        longest_bilateral_over30mm_s=max((e['duration_s'] for e in valid),default=0),
        first_qualified_s=valid[0]['start'] if valid else None,
        peak_gap_mm=1000*max(geom(r,b)['clearance'] for r in points),
        final_gap_mm=1000*geom(end,b)['clearance'],object=delta(points,pose),
        after_first_high_dy_mm=1000*(pose(end)[1]-pose(next(r for r in points if free(r)))[1]) if valid else None,
        final_fingers=sides(end,b),terminal_table=table(end,b),
        table_no_finger_s=tail[0]['time']-tail[-1]['time'] if tail else 0,
        table_tail_object=delta(tail[::-1],pose) if tail else None,
        table_tail_tcp=delta(tail[::-1],lambda r:r['tcp']) if tail else None,
        release_terminal_to_end_tcp=delta(after,lambda r:r['tcp']) if after else None,
        release_terminal_s=opens[-1]['time'] if opens else None,
        neighbor=delta(points,lambda r:geom(r,other)['xyz']),
        neighbor_table_samples=sum(linked_other for linked_other in (1 in geom(r,other)['links'] for r in points)),
        neighbor_touched_samples=sum(touch(r,other) for r in points))


def controls(root,ledger,boundary,targets):
    ops=list(rows(root/'control/audit.jsonl'))
    dispatch=[r for r in ledger if r['kind']=='dispatch']
    ids=[r['execution'] for r in dispatch]
    assert len(set(ids))==len(ids)==len(ops)-1
    assert [r['receipt']['execution'] for r in ops]==['init',*ids]
    assert [r['cmd'] for r in ops[1:]]==[e['cmd'] for e in dispatch]
    clocks=[x for x in rows(root/'clock.jsonl') if x['kind']=='input']
    assert [x['step'] for x in clocks]==list(range(ops[0]['end']+1,ops[-1]['end']+1))
    k=sum(e['kind']=='dispatch' for e in ledger[:boundary])
    by_id={i:[] for i in ids}
    events={e['id']:e for e in ledger}
    last=0
    for r in rows(root/'evaluation/a11.jsonl'):
        key=r['key'][0]
        if key=='init':continue
        i=ids.index(key)+1
        assert i in (last,last+1)
        last=i
        assert r['key'][1]=='panda-bound-2'
        by_id[key].append(r)
    summary=[]
    for i,(e,o) in enumerate(zip(dispatch,ops[1:]),1):
        receipt=o['receipt']
        key=e['execution']
        assert o['start']==ops[i-1]['end'] and o['end']-o['start']==receipt['steps']
        assert events[key]['kind']=='execution' and events[events[key]['decision']]['kind']=='decision'
        window=by_id[key]
        assert len(window)==receipt['steps']*25+1
        for j,x in enumerate(window):
            assert x['index']==([j//25+1,j%25+1] if j<len(window)-1 else [receipt['steps'],26])
            assert bool(x['terminal'])==(j==len(window)-1)
            assert abs(x['time']-o['start']*.05-j*.002)<1e-8
        effect=[v for v in ledger if v['kind']=='effect' and v.get('execution')==key]
        if receipt['status']=='segment_finished':
            assert len(effect)==1 and not [r for r in window if r['error']]
        else:
            assert len(effect)==0 and ledger[-1]['unknown'] and i==len(ids)
        row=dict(execution=key,operation=i,action=o['action'],start=o['start'],end=o['end'],
                 key_status=receipt['status'],first=receipt['first'],cmd=o['cmd'])
        if o['action']=='release':
            obj=targets[int(i>k)]
            row.update(off_table_samples=sum(not table(r,obj) for r in window),
                table_at_dispatch=table(window[0],obj),table_at_end=table(window[-1],obj),
                last_sides=sides(window[-1],obj),tcp=delta(window,lambda r:r['tcp']),
                max_gap_mm=max(geom(r,obj)['clearance'] for r in window)*1000)
        summary.append(row)
    pieces=([r for key in ids[:k]for r in by_id[key]],[r for key in ids[k:]for r in by_id[key]])
    return dict(operations=summary, goal_dispatches=[k,len(ids)-k],
        by_goal=[metrics(part,b) for part,b in zip(pieces,targets)],
        complete_trace=metrics(pieces[0]+pieces[1],targets[0]))


def check(n):
    pack='I01-R06PACKS'+str(n) if n>=12 else 'I01-R06PACK'+str(n)
    root,=(OUT.parent/pack/f'R06S{n:03d}').glob('?'*32)
    ledger_path,=root.glob('?'*32+'.jsonl')
    ledger=list(rows(ledger_path))
    assert ledger[-1]['kind']=='end'
    exchange_data=exchange(n,pack)
    first,join=[e for e in ledger if e['kind'] in ('current_user_task','research_followup')]
    boundary=ledger.index(join)
    before=ledger[boundary-1]
    assert before['kind']=='answer' and before['turn']==join['after_turn']
    src=OUT.parents[1]/'R05M-sources/9b0ee8a0/simulation'
    files={11:['rua_r06/S011-task.txt','rua_r06/S011-followup.txt'],
           12:['rua_r05/protocol/R05S005.txt','rua_r05/protocol/R05S003.txt'],
           13:['rua_r05/protocol/R05S005.txt','rua_r05/protocol/R05S003.txt']}[n]
    assert [(src/f).read_text().strip() for f in files]==[first['task'],join['task']]
    goals=[first,join]
    requests=[r for r in ledger if r['kind']=='charge']
    tools=Counter()
    usage=0
    capacities=Counter()
    refusals=[]
    delivered=[]
    change=None
    for i,c in enumerate(requests,1):
        wire=read(root/f'{i}.wire')
        resp=read(root/f'{i}.response')
        goal=goals[int(i>before['turn'])]
        assert user(wire)==dict(event_id=goal['id'],task=goal['task'])
        if i<=before['turn']:
            assert join['task'] not in json.dumps(wire)
        details=resp['usage']
        usage+=details['total_tokens']
        assert details['total_tokens']==details['prompt_tokens']+details['completion_tokens']
        assert c['spent']==usage and c['turn']==i
        capacities[wire['max_tokens']+details['prompt_tokens']]+=1
        choice,=resp['choices']
        msg=choice['message']
        if not msg.get('tool_calls'):
            answer,=[e for e in ledger if e['kind']=='answer' and e['turn']==i]
            assert choice['finish_reason']=='stop' and msg['content']==answer['text']
        calls=msg.get('tool_calls') or []
        for call in calls:
            fn=call['function']
            tools[fn['name']]+=1
            sensor = fn['name']=='sensor_history'
            row,=[e for e in ledger if e['kind'] in ('receipt','sensor_result') and e['call_id']==call['id']]
            assert (row['kind']=='sensor_result') == sensor
            if sensor:
                request,=[e for e in ledger if e['kind']=='sensor_request' and e['call_id']==call['id']]
                assert request['args']==json.loads(fn['arguments']) and ledger.index(request)<ledger.index(row)
                assert not row['result'].get('execution')
            reply=row['result']
            item=dict(turn=i,tool=fn['name'],status=reply.get('status'),execution=reply.get('execution'),
                      reason=reply.get('reason'),call_id=call['id'])
            if fn['name']=='gripper':item['arguments']=json.loads(fn['arguments'])
            if item['status']=='not_started':
                refusals.append(item)
                assert not item['execution']
            delivered.append(item)
        if i==1:
            reference,=(OUT.parent/'I01-R06PACK10/R06S010').glob('?'*32)
            change=differences(read(reference/'1.wire'),wire)
            change['same_fixture'] = fixture(reference)==fixture(root)
        if i==before['turn']+1:
            assert goal==join
    result=dict(raw=root.name,exchanges=exchange_data,turns=len(requests),total_tokens=usage,
                observed_prompt_plus_generation_capacity=capacities,initial_comparison_S010=change,
                tools=tools,refusals=refusals,delivered=delivered,join=join,
                answers=[e for e in ledger if e['kind']=='answer'],terminal=ledger[-1],
                physical=controls(root,ledger,boundary,(19,19 if n==11 else 21)))
    (OUT/f'S{n:03d}.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('original',n,len(requests),usage,'locked',ledger[-1]['locked'],'dispatches',
          result['physical']['goal_dispatches'],'declined',len(refusals),'initial',change)


if __name__=='__main__':
    check(int(sys.argv[1]))
