"""Read-only Qwen/Basalt archive adapter. Never dispatch or read evaluation."""
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def replay(folder):
    events=read(folder/'events.json')
    snap=None
    op=0
    previews={}
    advice=[]
    for i,req in enumerate(events['requests']):
        raw=(folder/f'{i}.request.json').read_bytes()
        d=json.loads(raw)
        answer=read(folder/f'{i}.response.json')
        fixed=answer.get('origin')=='fixed'
        calls={x['id']:x['function'] for x in answer['choices'][0]['message'].get('tool_calls') or []}
        row=dict(run=folder.name,turn=i,request_sha256=hashlib.sha256(raw).hexdigest(),
                 model=d['model'],budget=d.get('reasoning_effort'),tools=[x['function']['name'] for x in d['tools']],
                 origin='replay' if fixed else ('assisted' if advice else 'self'),
                 usage=req.get('usage'),latency_s=req['s'],actions=[])
        for c in events['calls']:
            if c['i']!=i:continue
            f=calls[c['id']]
            assert f['name']==c['tool']
            a=json.loads(f['arguments'])
            z=c['result']
            prev=previews.get(a.get('preview_id'))
            mismatch=(a.get('snapshot_id',snap)!=snap or a.get('after_operation',op)!=op
                      or ('preview_id' in a and (not prev or prev['snapshot']!=snap)))
            if 'after' in z:
                op=z['operation_number']
                snap=None
            frame=z.get('fresh_snapshot',z)
            snap=frame.get('snapshot_id',snap)
            for opt in z.get('preview',{}).get('options',[]):
                previews[opt['preview_id']]=dict(snapshot=snap,turn=i,query=a.get('query'),box=a.get('box'))
            review=z.get('independent_visual_review')
            if review:
                advice.append(dict(operation=op,snapshot=snap,claim='identity',review=review))
            row['actions'].append(dict(tool=c['tool'],id=c['id'],args=a,source_preview=prev,
                stale=mismatch,operation=op,snapshot_after=snap,status=z.get('status'),
                reason=z.get('reason'),evidence=advice[-1] if review else None))
        yield row


if __name__=='__main__':
    root=Path('runs')
    seen=set()
    for slot in sorted(root.glob('*18f/*/run.json')):
        if slot.parts[1][:-3] not in ('QA','DZ','DD','DN','DT','DX','DG'):continue
        p=root/read(slot)['run']
        if p in seen:continue
        seen.add(p)
        for row in replay(p):
            print(json.dumps(row,ensure_ascii=False))
