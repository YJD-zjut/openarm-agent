"""Frozen S023 voluntary read. Only the read result changes, never dispatch."""
import json,sys,tempfile
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
from rua_r05.experience_source import delivered
from rua_r05.workspace import Session
from rua_r05.assets import Assets
from rua_r05.signal_history import check,one

SOURCE='ad765c62a0fd4546a9d7c5dd907bcc94'
CONTEXT='3ea5b5f29dc6457da1ac2da141b94318'
SOURCE_ID='call_cb411891d39f434a93525fd7'
QUERY_ID='call_dcaead05846446c8b31859e9'

def verified(root,label,turn,cid):
    value,cond,src=delivered(root,turn,cid)
    hashes={p:h for h,p in (line.split(maxsplit=1) for line in
        Path(f'rua_r05/results/{label}/originals.sha256').read_text().splitlines())}
    check(all(hashes[root.name+'/'+n]==v for n,v in src['source_hashes'].items()),'frozen originals')
    check(value['tool_was_offered'],'tool')
    return value,cond,src

def derive(rows,events):
    check(len(rows)==8,'source point count')
    children=[e for e in events if e['kind']=='g2_intent' and e.get('parent')==SOURCE_ID]
    check(len(children)==len(rows) and len({e['cid'] for e in children})==len(rows),'child ids')
    for p,c in zip(rows,children):
        r=one(e['result'] for e in events if e['kind']=='receipt' and e['call_id']==c['cid'])
        q=r['query']
        check(c['tool']=='surface_point' and c['args']==q and q['camera']=='agentview'
            and r['status']=='read' and q['snapshot_id']==children[0]['args']['snapshot_id']
            and p==dict(px=[q['x'],q['y']],world=r['world_m'],span=r['depth_span_m']),'point source')
    check(len({tuple(p['px']) for p in rows})==len(rows),'duplicate pixel')
    def span(points):return max(points)-min(points)
    return dict(source='Researcher computed from historical surface_point replies only',
        camera='agentview',same_snapshot=True,points=len(rows),
        world_range_m=[span([p['world'][i] for p in rows]) for i in range(3)],
        local_depth_span_range_m=[f(p['span'] for p in rows) for f in (min,max)],
        scope='One historical view. A small local depth span did not imply equal world heights across pixels. '
              'No instance identity, grasp center, present location or action validity established.')

def query(path):
    s=object.__new__(Session)
    s.diagnostic=None;s.unknown=False;s.seen=set();s.source='offline query comparison'
    s.snapshot=None;s.arm=SimpleNamespace(run=path.parent);s.memory_path=path
    s.event=lambda *a,**kw:None
    return s.actor(QUERY_ID,'query_memory',{})

def build(root):
    context=root/CONTEXT
    old,_,_=verified(context,'S023',76,QUERY_ID)
    check(old['request']==dict(tool='query_memory',arguments={}) and not old['feedback']['memory']['results'],'actual empty query')
    value,cond,source=verified(root/SOURCE,'S022',79,SOURCE_ID)
    fb=value['feedback']
    check(value['request']['tool']=='workspace' and fb['status']=='read' and not fb['dispatched_executions'],'no movement')
    events=list(map(json.loads,one((root/SOURCE).glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    summary=derive(fb['output']['result'],events)
    raw=(context/'77.wire').read_bytes()
    results=[]
    for tag,mode in [('D165','empty'),('D166','raw'),('D167','scoped')]:
        wire=json.loads(raw)
        last=wire['messages'][-1]
        check(last['tool_call_id']==QUERY_ID and json.loads(last['content'])==old['feedback'],'last receipt')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'memory.jsonl'
            if mode!='empty':
                record=dict(kind='raw experience',content=value,conditions=cond,verification='unverified')
                if mode=='scoped':record['derived_candidate']=summary
                Assets(path).put(SOURCE_ID,record,source)
            receipt=query(path)
        check(receipt['status']=='read' and len(receipt['memory']['results'])==int(mode!='empty'),'read')
        last['content']=json.dumps(receipt,separators=(',',':'))
        if mode=='empty':check(wire==json.loads(raw),'original drift')
        results.append((tag,mode,wire))
    return results

def requests(root):
    from r01_v2_count import count
    from r04b_window import room
    rows=[]
    for tag,mode,w in build(root):
        w['max_tokens']=4096
        tokens=count(w)
        w['max_tokens']=room(tokens)
        check(count(w,output_limit=w['max_tokens'],adaptive=True,engine_window=True)==tokens,'count')
        check(w['model']=='qwen4' and w['temperature']==0 and w['reasoning_effort']=='low','model')
        raw=json.dumps(w).encode()
        if mode=='empty':
            raw=(root/CONTEXT/'77.wire').read_bytes()
            check(w==json.loads(raw),'empty changed')
        rows.append((dict(tag=tag,mode=mode,prompt=tokens,limit=w['max_tokens'],sha=sha256(raw).hexdigest()),raw))
    return rows

if __name__=='__main__':
    rows=requests(Path(sys.argv[1]))
    meta=[x for x,_ in rows]
    if len(sys.argv)==2:print(json.dumps(meta,indent=2))
    elif len(sys.argv)==4:
        from rua_r05.endpoint_probe import run
        from r01_v2_agent import send_http
        check(meta==json.loads(Path(sys.argv[2]).read_bytes()),'freeze')
        run(rows,Path(sys.argv[3]),send_http)
    else:raise ValueError('source [manifest new_directory]')
