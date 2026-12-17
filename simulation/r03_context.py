"""CR-A/B: retain the real last tool round, initial task and latest full observation."""
import json,hashlib

def shrink(messages):
    last=max(i for i,m in enumerate(messages) if m['role']=='assistant')
    image=max(i for i,m in enumerate(messages) if isinstance(m.get('content'),list) and not m['content'][0].get('text','').startswith('Historical only.') and sum(z['type']=='image_url' for z in m['content'])==2)
    refs=[]
    for i,m in enumerate(messages[2:last],2):
        if m['role']=='assistant':
            refs.append(dict(index=i,calls=[a['function'] for a in m.get('tool_calls',[])]))
        if m['role']=='tool':
            v=json.loads(m['content'])
            refs.append(dict(index=i,**{k:v[k] for k in ('status','reason','execution','ref','snapshot_id','fresh') if k in v}))
    note=dict(role='user',content='Historical references (not active instructions). Earlier images may be stale. Use recall(index) for a prior text record. '+json.dumps(refs))
    return messages[:2]+[note]+([messages[image]] if image<last else [])+messages[last:]
