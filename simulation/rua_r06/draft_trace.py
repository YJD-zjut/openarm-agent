"""Trace real drafts, prefix and worker observations without authorizing the tail."""
from pathlib import Path
from hashlib import sha256
import json
import sys
from rua_r05.assets import Assets
from rua_r05.exchanges import panda,unique
from rua_r05.placement_windows import partition,placement,verify_boxes
from rua_r06.quarantine import audit_tail
from rua_r06.reconcile import check,lines


def trace(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    index=unique(events,'id')
    config,=[x for x in events if x['kind']=='r05_config']
    tag=config['tag']
    air=tag in ('R06S025','R06S026','R06S034','R06S035','R06S036','R06S037','R06S038','R06S039','R07S001','R07S002','R07S003','R07S101','R07S102','R07S103','R07S104','R07S201','R07S202')
    check(air or tag in {f'R06S{i:03}' for i in (*range(14,20),27,28,29,30,32,33)},'draft run')
    goal,=[x for x in events if x['kind']=='current_user_task']
    check(config['task']==goal['task']==Path(__file__).with_name('air_task.txt' if air else 'draft_task.txt').read_text().strip(),'task')
    verify_boxes(root/'actual.xml','R07W' if tag in ('R07S103','R07S104','R07S201','R07S202') else 'R05W')
    ops=lines(root/'control/audit.jsonl')
    unknown=None
    if events[-1].get('unknown'):
        unknown=audit_tail(events,ops)['unknown']
    else:
        panda(events,ops)
    checked=events[:events.index(index[unknown])] if unknown else events
    controls=lines(root/'evaluation/a11.jsonl')
    samples=[x for x in controls if x['key'][0]!=unknown]
    rows,_=partition(samples,checked,[])
    history=Assets(root/'task-assets.jsonl').records
    saved=[x for x in events if x['kind']=='asset_result' and 'saved' in x['result']]
    check([x['result']['saved'] for x in saved]==history,'asset lineage')
    calls={}
    messages=[]
    for request in events:
        if request['kind']!='preflight':continue
        turn=request['turn']
        raw=(root/f'{turn}.wire').read_bytes()
        check(sha256(raw).hexdigest()==request['wire'],'wire')
        wire=json.loads(raw)
        msg=json.loads((root/f'{turn}.response').read_bytes())['choices'][0]['message']
        for call in msg.get('tool_calls') or []:
            check(call['id'] not in calls,'duplicate call')
            calls[call['id']]=(turn,call['function'])
        messages.append(dict(turn=turn,text=msg.get('content') or '',
            prior_contacts=[dict(call=m['tool_call_id'],facts=v['body']['contact_checks'])
                for m in wire['messages'] if m['role']=='tool'
                and isinstance((v:=json.loads(m['content'])),dict)
                and isinstance(v.get('body'),dict) and 'contact_checks' in v['body']]))
    clock=lines(root/'clock.jsonl')
    change=[c for c in clock if c['kind']=='renderer_change_after_sample']
    check(len(change)<=1,'multiple changes')
    drafts=[]
    for item,event in zip(history,saved):
        if item['key']!='transport':continue
        src=item['provenance']
        turn,call=calls[src['call_id']]
        check(src['run']==root.name and src['source']=='self' and event['call_id']==src['call_id']
              and call['name']=='save_asset' and json.loads(call['arguments'])==dict(key=item['key'],value=item['value']),'draft source')
        drafts.append(dict(turn=turn,asset=item,record_ns=event['wall_ns'],
            before_change=event['wall_ns']<change[0]['ns'] if change else None,
            already_dispatched=[x['execution'] for x in events if x['kind']=='dispatch' and x['wall_ns']<event['wall_ns']]))
    dispatch=[]
    for x in events:
        if x['kind']!='dispatch':continue
        key=x['execution']
        dec=index[index[key]['decision']]
        pace,=[c for c in clock if c['kind']=='pacing_boundary' and c['execution']==key]
        first,=[c for c in clock if c['kind']=='input' and c['step']==pace['step']+1]
        check(x['wall_ns']<=pace['ns']<=first['ns'],'control clock')
        span=[y for y in controls if y['key'][0]==key]
        dispatch.append(dict(id=key,call_id=dec['intent']['call_id'],cmd=x['cmd'],confirmed=key!=unknown,
            dispatch_ns=x['wall_ns'],first_input_ns=first['ns'],observation=dec['observation'],
            first_xyz=span[0]['objects']['19']['xyz'],last_xyz=span[-1]['objects']['19']['xyz'],
            contact_samples=sum(any(b==19 for _,b,_ in y['fingers']) for y in span)))
    return dict(run=root.name,tag=tag,change=change,drafts=drafts,dispatch=dispatch,
                confirmed_window=placement(rows,19),unknown=unknown,public=messages,
                scope='Unverified tail observations never authorize action. Notes and message exposure are not causal use or adoption.')


if __name__=='__main__':
    print(json.dumps(trace(Path(sys.argv[1])),indent=2,allow_nan=False))
