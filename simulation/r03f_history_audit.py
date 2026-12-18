"""Construct the same projection from previously sent receipts, never evaluator state."""
import sys,json
from r03f_evidence import root,events
from r03f_history_effect import keep,from_history
def history(w):
    m=w['messages'][2]['content']
    if not isinstance(m,str) or not m.startswith('Historical references '):return []
    return json.JSONDecoder().raw_decode(m.partition('record. ')[2])[0]

def audit(tag):
    d=root/tag
    log=events(tag)
    accepted={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    files=json.loads((d/'files.json').read_bytes())
    past={}
    rows=[]
    for f in sorted(d.glob('*.wire.refs'),key=lambda p:int(p.name.split('.')[0])):
        name=f.name[:-5]
        if files[name] not in accepted:continue
        w=json.loads(f.read_bytes())
        v=keep(w,past)
        assert w['messages'][3:]==v['messages'][3:]
        added=[]
        for raw,new in zip(history(w),history(v),strict=True):
            rec=new.pop('historical_boundary_only',None)
            assert raw==new
            if rec:added.append((raw['index'],rec['action'],rec['stop']))
        rows.append(dict(turn=int(name.split('.')[0]),added=added))
        past.update(from_history(w['messages']))
    return rows
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for tag in sys.argv[1:]:print(json.dumps(dict(tag=tag,rows=audit(tag))))
