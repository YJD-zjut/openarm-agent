"""After exit: verify provenance and conservation of requests. No actor or privileged evaluation."""
import sys,json,hashlib
from pathlib import Path
from rua_r08.retain import historical
from rua_r08.visibility import check

def audit(root):
    base=check(root)
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    prep={};prior={};pending=None;goal=None;rows=[]
    for e in events:
        k=e['kind']
        if k in ('current_user_task','research_followup'):goal=e['id']
        if k=='gallery_prepared':
            assert e['run']==root.name and e['consumer']==goal
            prep[e['call_id']]=e
        if k=='grid_projection':
            assert pending is None
            pending=e
        if k!='preflight':continue
        t=e['turn']
        w=json.loads((root/f'{t}.wire').read_bytes())
        shots=[m for m in w['messages'] if historical(m)]
        if pending:
            cid=pending['call_id']
            assert prep[cid]['consumer']==goal==pending['consumer'] and root.name==pending['run']
            if pending['selected']:
                assert len(shots)==1 and w['messages'][1]==shots[0]
                assert prior[cid][0]<t and prior[cid][1]==shots[0]
                assert pending['prompt_if_used']==e.get('expected',e['flat'])
            else:assert not shots
            rows.append(dict(turn=t,source=cid,selected=pending['selected']))
            pending=None
        else:
            for m in shots:
                import base64
                sha=hashlib.sha256(base64.b64decode(m['content'][1]['image_url']['url'].split(',')[1])).hexdigest()
                for cid,item in prep.items():
                    if item['grid']['image_sha256']==sha and any(x.get('tool_call_id')==cid for x in w['messages']):
                        prior.setdefault(cid,(t,m))
    assert pending is None
    return dict(visibility=base,projection=rows)
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
