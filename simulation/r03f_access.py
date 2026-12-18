"""Which measured facts reached a tool-capable turn? Never infer that a read was understood."""
import json,sys
from r03f_evidence import events,root
from r03e_wire import audit

def access(tag):
    log=events(tag)
    d=root/tag
    accepted={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    turns=audit(tag)['turns']
    files=json.loads((d/'files.json').read_bytes())
    sent={}
    for t in turns:
        i=t['turn']
        if files[f'{i}.wire'] not in accepted:continue
        w=json.loads((d/f'{i}.wire.refs').read_bytes())
        for m in w['messages']:
            if m['role']=='tool':
                sent.setdefault(m['tool_call_id'],[]).append((i,json.loads(m['content']),'gripper' in [v['function']['name'] for v in w.get('tools',[])]))
    out=[]
    for x in log:
        if x['kind']!='receipt':continue
        r=x['result']
        p=r.get('physical_feedback')
        if not p and r['status']!='not_started':continue
        msg=sent.get(x['call_id'],[])
        if p:
            msg=[v for v in msg if v[1].get('execution')==r['execution'] and v[1].get('physical_feedback')==p]
        else:msg=[v for v in msg if v[1].get('reason')==r.get('reason')]
        out.append(dict(action=p['request']['name'] if p else None,
            result=p['stop'] if p else r.get('reason'),direct_turn=msg[0][0] if msg else None,
            gripper_offered=any(v[2] for v in msg)))
    return out

if __name__=='__main__':
    for t in sys.argv[1:]:print(t,json.dumps(access(t)))
