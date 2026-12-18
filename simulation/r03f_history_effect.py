"""Read-only projection onto existing historical references. No extra simulation reads."""
import json

def keep(payload,records):
    messages=payload['messages']
    if len(messages)<3:return payload
    m=messages[2]
    note=m.get('content')
    if m['role']!='user' or not isinstance(note,str) or not note.startswith('Historical references '):return payload
    prefix,sep,data=note.partition('record. ')
    if not sep:raise ValueError('history')
    refs,end=json.JSONDecoder().raw_decode(data)
    for ref in refs:
        key=ref.get('execution')
        if not key or key not in records:continue
        r=records[key]
        if r['execution']!=key or ref.get('status')!=r['status']:raise ValueError('record mismatch')
        p=r.get('physical_feedback')
        if not p:continue
        item=dict(stop=p['stop'],action=p['request']['name'])
        b=r.get('body')
        if p['stop']!='unknown' and b and b.get('status')=='confirmed':
            if b['steps']!=p['end_step'] or b['time']!=p['end_s']:raise ValueError('time mismatch')
            item.update(step=b['steps'],sim_s=b['time'],eef_world_m=b['eef'],gap_m=b['gap_m'],
                        contact_checks=b['contact_checks'])
            if 'grip' in p['accepted']:item['command']=p['request']['args']['command']
        ref['historical_boundary_only']=item
    text=prefix+sep+json.dumps(refs,separators=(',',':'),allow_nan=False)+data[end:]
    return dict(payload,messages=[*messages[:2],dict(m,content=text),*messages[3:]])

def from_history(messages):
    entries={}
    for m in messages:
        if m['role']!='tool':continue
        r=json.loads(m['content'])
        if not isinstance(r,dict) or not r.get('physical_feedback'):continue
        key=r['execution']
        if key in entries and entries[key]!=r:raise ValueError('duplicate execution')
        entries[key]=r
    return entries
