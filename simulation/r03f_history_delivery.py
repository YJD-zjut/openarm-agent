"""Validate every retained boundary against earlier actual tool receipts on accepted requests."""
import sys,json
from r03f_history_audit import root,events,history,from_history,keep

def check(tag):
    d=root/tag
    log=events(tag)
    files=json.loads((d/'files.json').read_bytes())
    sent={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    bycall={e['call_id']:e['result'] for e in log if e['kind']=='receipt'}
    intents={e['intent']['call_id']:e['intent'] for e in log if e['kind']=='decision'}
    known={}
    turns=[]
    for f in sorted(d.glob('*.wire.refs'),key=lambda p:int(p.name.split('.')[0])):
        if files[f.name[:-5]] not in sent:continue
        w=json.loads(f.read_bytes())
        if history(w):
            rows=history(w)
            shown=[(r['execution'],r['historical_boundary_only']['stop']) for r in rows if 'historical_boundary_only' in r]
            assert all(exec_id in known for exec_id,_ in shown)
            note=w['messages'][2]
            head,sep,data=note['content'].partition('record. ')
            _,end=json.JSONDecoder().raw_decode(data)
            for r in rows:r.pop('historical_boundary_only',None)
            baseline=dict(note,content=head+sep+json.dumps(rows,separators=(',',':'))+data[end:])
            assert keep(dict(messages=[*w['messages'][:2],baseline]),known)['messages'][2]==note
            if shown:turns.append((int(f.name.split('.')[0]),shown))
        for m in w['messages']:
            if m['role']=='tool' and json.loads(m['content']).get('physical_feedback'):
                cid=m['tool_call_id']
                expected=bycall[cid]
                intent=intents[cid]
                if intent['name']=='move' and 'resolved' in expected:
                    # r01_a11.Local.actor adds these after logging the physical receipt.
                    assert expected['physical_feedback']['request']['args']==intent['args']
                    expected=dict(expected,original_move=intent['args'],resolved_frame='world point m, orientation xyzw')
                assert json.loads(m['content'])==expected
        known.update(from_history(w['messages']))
    return dict(tag=tag,accepted=len(sent),retained_turns=len(turns),turns=turns)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for tag in sys.argv[1:]:print(json.dumps(check(tag)))
