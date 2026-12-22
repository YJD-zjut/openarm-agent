"""Audit all archived diagnostic turns. No invocation, action, or fabricated receipt."""
from pathlib import Path
from hashlib import sha256
import json,re,sys
from rua_r05.archive_prompt import DUAL, DETAIL, project, restricted
from r03g2_context import directory

def audit(root):
    ledger,=root.glob('?'*32+'.jsonl')
    hashes={e['turn']:e['wire'] for e in map(json.loads,ledger.open()) if e['kind']=='preflight'}
    turns={}
    for n,h in hashes.items():
        raw=(root/f'{n}.wire').read_bytes()
        assert sha256(raw).hexdigest()==h
        w=json.loads(raw)
        new=project(w)
        if not restricted(w):
            assert w is new
            continue
        head=w['messages'][0]['content']
        views=json.JSONDecoder().raw_decode(head.split(DUAL)[1])[0]
        detail=json.JSONDecoder().raw_decode(head.split(DETAIL)[1])[0] if DETAIL in head else {}
        page=w['messages'][2]['content']
        match=re.fullmatch(r'Historical directory only. Earlier assistant/tool records are retrievable via recall\(index\), original message indices 2 through (\d+)\. Not a current observation. Last historical entry: (\d+)',page)
        assert match
        # Exercise the new page renderer using only the two surviving indices.
        last,index=map(int,match.groups())
        sample=dict(w,messages=[*w['messages'][:2],dict(role='user',content='Historical references record. '+json.dumps([dict(index=index)]))])
        replacement=directory(sample,[dict(role='user')]*(last+1)+[dict(role='assistant')])['messages'][2]
        assert 'recall' not in replacement['content']+new['messages'][0]['content']
        assert new['messages'][1:]==w['messages'][1:] and new['tools']==w['tools']
        assert json.JSONDecoder().raw_decode(new['messages'][0]['content'].split('Historical dual views via past_view(index): ')[1])[0]==views
        resp=(root/f'{n}.response').read_bytes()
        calls=json.loads(resp)['choices'][0]['message'].get('tool_calls') or []
        results=[]
        for c in calls:
            fn=c['function']
            i=json.loads(fn['arguments']).get('index')
            successor=json.loads((root/f'{n+1}.wire').read_bytes())
            receipt,=[json.loads(m['content']) for m in successor['messages'] if m.get('tool_call_id')==c['id']]
            results.append(dict(tool=fn['name'],index=i,dual=i in views,detail=str(i) in detail,
                                status=receipt['status'],reason=receipt.get('reason'),id=c['id']))
        turns[n]=dict(wire=h,response=sha256(resp).hexdigest(),dual=views,detail=list(detail),calls=results)
    return turns

print(json.dumps({Path(d).name:audit(Path(d)) for d in sys.argv[1:]},indent=2))
