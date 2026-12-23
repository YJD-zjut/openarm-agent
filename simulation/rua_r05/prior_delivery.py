"""Check what reached native requests, not whether it was trusted or acted upon."""
import json
from hashlib import sha256
from pathlib import Path
from rua_r05.signal_history import check,one


def audit(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    check(events[-1]['kind']=='end','not closed')
    snaps=[]
    rows={}
    for e in events:
        if e['kind']=='sample':
            snaps.append((e['snapshot_id'],e['state']['steps'],e['hashes']))
        if e['kind']!='workspace_plan':
            continue
        rec=e['record']
        pred=rec['prediction']
        old=pred.get('prior_depth')
        check(snaps[-1][0]==rec['snapshot'],'current binding')
        if old:
            check(len(snaps)>1 and snaps[-2][:2]==(old['snapshot'],old['step']),'prior binding')
        rows[rec['ref']]=dict(snapshot=rec['snapshot'],args=rec['args'],peak=pred['peak'],
                              previous=old,turns=[],
                              identical_capture_hashes=snaps[-2][2]==snaps[-1][2] if old else None)
    for e in events:
        if e['kind']!='preflight':
            continue
        n=e['turn']
        path=root/f'{n}.wire'
        blob=path.read_bytes()
        check(sha256(blob).hexdigest()==e['wire'],'preflight')
        for m in json.loads(blob)['messages']:
            if m['role']!='tool' or not isinstance(m['content'],str):
                continue
            try:
                body=json.loads(m['content'])
            except ValueError:
                continue
            if not isinstance(body,dict) or not isinstance(body.get('prediction'),dict):
                continue
            ref=body.get('ref')
            if ref not in rows:
                continue
            row=rows[ref]
            p=body['prediction']
            check(row['snapshot']==body['snapshot'] and row['args']==body['args'] and
                  row['peak']==p['peak'] and row['previous']==p.get('prior_depth'),'plan changed')
            if (root/f'{n}.response').exists():
                row['turns'].append(n)
    return rows


if __name__=='__main__':
    import sys
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
