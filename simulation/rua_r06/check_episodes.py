"""Reconstruct the tool receipts available to the model at each physical boundary."""
from pathlib import Path
import json,sys
from rua_r06.episodes import episodes


def reconstruct(root):
    ledger=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    tasks=[]
    for row in ledger:
        if row['kind'] in ('current_user_task','research_followup'):
            tasks.append(dict(id=row['id'],moves=[]))
        if row['kind']!='receipt':continue
        result=row['result']
        if 'physical_feedback' not in result:continue
        tasks[-1]['moves'].append(result)
    for t in tasks:
        h=[dict(role='tool',content=json.dumps(r)) for r in t['moves']]
        t['checks']=[]
        for i,r in enumerate(t['moves'],1):
            state=(r.get('body') or {}).get('id')
            if not state:
                assert episodes(h[:i],0,t['id'],'missing') is None
                t['checks'].append([r.get('execution'),None])
                continue
            summary=episodes(h[:i],0,t['id'],state)
            t['checks'].append([r['execution'],len(summary['samples']) if summary else None])
            assert episodes(h[:i],0,t['id'],'different') is None
        t.pop('moves')
    return tasks

if __name__=='__main__':print(json.dumps(reconstruct(Path(sys.argv[1])),indent=2))
