"""Audit on the first actual returned request, not on preparation or later projections."""
import sys,json,base64,hashlib
from pathlib import Path
from rua_r08.retain import historical
from rua_r08.coverage import identity

def review(root):
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['kind']=='end'
    wires={e['wire'] for e in events if e['kind']=='delivery' and e['accepted_response']}
    sent={};pending={};notes={};rows=[]
    for e in events:
        k=e['kind']
        if k in ('current_user_task','research_followup'):
            sent.clear()
            goal=e['id']
        if k=='gallery_prepared':
            assert e['run']==root.name and e['consumer']==goal
            pending[e['call_id']]=e
        if k=='coverage_note':
            cid=e['call_id']
            assert cid in pending and e['previous']==sent.get(identity(pending[cid]))
            notes[cid]=e['previous']
        if k!='preflight':continue
        b=(root/f"{e['turn']}.wire").read_bytes()
        assert hashlib.sha256(b).hexdigest()==e['wire'] and e['wire'] in wires
        m=json.loads(b)['messages']
        ids={r.get('tool_call_id') for r in m}
        for cid,req in pending.items():
            key=identity(req)
            prior=sent.get(key)
            shots=[a for a in m if historical(a) and hashlib.sha256(base64.b64decode(a['content'][1]['image_url']['url'].split(',')[1])).hexdigest()==key[3]]
            delivered=cid in ids and len(shots)==1
            if delivered:
                assert ('Same recorded frames and pixels' in shots[0]['content'][0]['text'])==(cid in notes and bool(prior))
                sent[key]=cid
            rows.append(dict(turn=e['turn'],call=cid,prior=prior,delivered=delivered,note=cid in notes and bool(prior)))
        pending.clear()
    return dict(prepared=len(rows)+len(pending),delivered=sum(r['delivered'] for r in rows),repeat=sum(bool(r['prior']) and r['delivered'] for r in rows),notes=len(notes),rows=rows)
if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1])),indent=2))
