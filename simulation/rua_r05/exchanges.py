"""Offline, cross-body evidence for single model calls and next-wire feedback.

Native execution namespaces remain separate. Missing links cannot be inferred
from a later task result. No online policy, reward or safety use.
"""
import json
from pathlib import Path
from hashlib import sha256
from r01_reconcile import digest


def unique(rows, key):
    out={}
    for r in rows:
        k=r[key]
        if not isinstance(k,str) or not k or k in out:
            raise ValueError('missing or duplicate '+key)
        out[k]=r
    return out


def panda(events, audits):
    if events[-1]['kind']!='end':
        raise ValueError('unfinished ledger')
    return panda_links(events,audits)


def panda_links(events,audits):
    """Validate a closed set of executions only. No claim about session termination."""
    index=unique(events,'id')
    def by(kind):
        return unique((e for e in events if e['kind']==kind),'execution')
    boundaries,dispatch,effects,experiences=map(by,['boundary','dispatch','effect','experience'])
    executions={e['id'] for e in events if e['kind']=='execution'}
    if not all(set(k)==executions for k in (boundaries,dispatch,effects,experiences)):
        raise ValueError('incomplete execution chain')
    linked={}
    intents=unique((e for e in events if e['kind']=='g2_intent'),'cid')
    approvals=unique((e for e in events if e['kind']=='authorized'),'decision')
    for op in audits:
        key=op['receipt']['execution']
        if key=='init':continue
        execution=index[key]
        dec=index[execution['decision']]
        obs=index[execution['observation']]
        exp=experiences[key]
        proof=boundaries[key]['proof']
        eff=effects[key]['result']
        cid=dec['intent']['call_id']
        if not (key in executions and execution['id']==key and dec['id'] in approvals and dec['kind']=='decision' and obs['kind']=='observation'
                and exp['observation']==obs['id']==dec['observation']
                and exp['decision']==dec['id'] and proof['execution']==eff['execution']==key
                and proof['command_hash']==digest(dispatch[key]['cmd'])==digest(op['cmd'])
                and proof['audit_hash']==digest(op) and digest(eff)==exp['receipt_hash']
                and exp['status']==eff['status'] and exp['operation']==eff['operation_number']):
            raise ValueError('inconsistent panda chain '+key)
        if key in linked:raise ValueError('duplicate operation')
        linked[key]=dict(call_id=cid,execution=key,observation=obs['id'],decision=dec['id'],
                         backend_tool=dec['intent']['name'],experience=exp['id'],
                         authorization=approvals[dec['id']]['id'],native=intents[cid],
                         status=eff['status'],source=dec['source'],effect=eff)
    if set(linked)!=executions:raise ValueError('missing audit')
    return linked


def verify_openarm(root,op,call,feedback):
    if not (op['tool']==call['name'] and op['intent']==json.loads(call['arguments'])
            and all(op[s]['run_id']==root.name for s in ('actual_before','actual_after'))
            and op['actual_before']['operation_number']+1==op['operation_number']==op['actual_after']['operation_number']
            and all(k in feedback and feedback[k]==op[k] for k in
                    ('operation_number','attempt_id','status','partial','observation_before','intent','halted'))):
        raise ValueError('inconsistent OpenArm link')
    return dict(execution=op['attempt_id'],observation=op['observation_before'],
                backend_tool=op['tool'],status=op['status'],partial=op['partial'])


def audit(root,body):
    root=Path(root)
    hashes={}
    def load(f,lines=False):
        raw=(root/f).read_bytes()
        hashes[str(f)]=sha256(raw).hexdigest()
        return list(map(json.loads,raw.splitlines())) if lines else json.loads(raw)
    if body=='Panda':
        ledger,=[p.name for p in root.glob('*.jsonl') if len(p.stem)==32]
        events=load(ledger,True)
        if any(e['id']!=f'{Path(ledger).stem}/{i}' for i,e in enumerate(events,1)):
            raise ValueError('ledger order or identity')
        operations=panda(events,load('control/audit.jsonl',True))
        suffix='.wire'
        first=1
    elif body=='OpenArm':
        operations=unique(load('operations.json'),'attempt_id')
        suffix='.request.json'
        first=0
    else:
        raise ValueError('unknown body')
    numbers=sorted(int(p.name.split('.')[0]) for p in root.glob('*'+suffix))
    if not numbers or numbers!=list(range(first,first+len(numbers))):
        raise ValueError('missing request')
    rows=[]
    seen=set()
    bound=set()
    tokens=0
    prior=[]
    for n in numbers:
        request=load(str(n)+suffix)
        for row in prior:
            cid=row['call_id']
            feedback=[m for m in request['messages'] if m['role']=='tool' and m.get('tool_call_id')==cid]
            history=[c for m in request['messages'] if m['role']=='assistant'
                     for c in m.get('tool_calls') or [] if c.get('id')==cid]
            if len(feedback)>1 or len(history)>1:raise ValueError('ambiguous next wire')
            row['next_wire_receipt']=bool(feedback)
            if not feedback:continue
            if not history or history[0]['function']!=row['function']:
                row['history_exact']=False
                continue
            row['history_exact']=True
            value=json.loads(feedback[0]['content'])
            if not isinstance(value,dict):continue
            if body=='Panda' and isinstance(value.get('receipt'),dict):
                row['physical_stop']=value.get('physical_stop')
                value=value['receipt']
            row['dispatched']=value.get('dispatched')
            row['reason']=value.get('reason',value.get('error'))
            key=value.get('execution' if body=='Panda' else 'attempt_id')
            if not key:continue
            if body=='Panda':
                op=operations[key]
                if op['call_id']!=cid:
                    row['historical_reference']=key
                    continue
                native=op['native']
                if native['tool']!=row['function']['name'] or native['args']!=json.loads(row['function']['arguments']):
                    raise ValueError('Panda intent differs from model call')
                if not all(k in value and value[k]==v for k,v in op['effect'].items()):
                    raise ValueError('Panda receipt mismatch')
                row['link']={k:v for k,v in op.items() if k not in ('effect','native')}
            else:
                row['link']=verify_openarm(root,operations[key],row['function'],value)
            if key in bound:raise ValueError('duplicate execution reference')
            bound.add(key)
        response=load(str(n)+('.response' if body=='Panda' else '.response.json'))
        tokens+=response['usage']['total_tokens']
        choice,=response['choices']
        prior=[]
        for call in choice['message'].get('tool_calls') or []:
            cid=call['id']
            if not cid or cid in seen:raise ValueError('ambiguous model call')
            seen.add(cid)
            prior.append(dict(request=n,call_id=cid,function=call['function'],next_wire_receipt=None))
        rows.extend(prior)
    return dict(body=body,run=root.name,requests=len(numbers),root_tokens=tokens,
                calls=rows,execution_count=len(operations),not_bound_to_next_wire=sorted(set(operations)-bound),
                input_sha256=hashes,task_outcome=None,learning_eligibility=None,
                scope='Direct next-wire model call linkage only; no proof of causal use, physical success or training eligibility.')


if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[2],sys.argv[1]),ensure_ascii=False,indent=2))
