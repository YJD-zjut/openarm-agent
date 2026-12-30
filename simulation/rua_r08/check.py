"""Physical and actor-side evidence for one yellow relocation. After exit only."""
import json,sys,math
from pathlib import Path
from rua_r07m.panda import opposed

def summary(root):
    def load(file):return list(map(json.loads,file.read_bytes().splitlines()))
    e=load(next(root.glob('?'*32+'.jsonl')))
    assert e[-1]['kind']=='end'
    frames=load(root/'evaluation/a11.jsonl')
    records=[r for r in frames if r['action']!='reset']
    def target(r):return r['objects']['19']
    def point(r):return target(r)['xyz']
    free=[r for r in records if opposed(r) and not target(r)['links'] and target(r)['clearance']>0]
    end=[]
    for r in reversed(records):
        if set(target(r)['links'])!={1} or any(y==19 for x,y,_ in r['fingers']):break
        end.append(r)
    end.reverse()
    by={}
    for r in records:by.setdefault(r['key'][0],[]).append(r)
    closes=[dict(execution=k,samples=len(v),opposed=sum(map(opposed,v))) for k,v in by.items() if v[0]['action']=='close']
    rows=[]
    for x in e:
        if x['kind']=='preflight':
            t=x['turn']
            reply=json.loads((root/f'{t}.response').read_bytes())
            m=reply['choices'][0]['message']
            tools=[c['function']['name'] for c in m.get('tool_calls') or []]
            data=json.loads((root/f'{t}.wire').read_bytes())
            f=next((a['function'] for a in data['tools'] if a['function']['name']=='move'),None)
            opt=bool(f and f['parameters']['properties'].get('continuation',{}).get('description'))
            rows.append(dict(turn=t,generated=reply['usage']['completion_tokens'],calls=tools,
                             option_contract=opt,relations=sum('visible_pad_intervals' in str(a.get('content')) for a in data['messages'] if a['role']=='tool'),results=[]))
        if x['kind']=='receipt' and rows:
            v=x['result']
            rows[-1]['results'].append([v['status'],v.get('reason'),v.get('execution')])
    return dict(unknown=e[-1]['unknown'],closes=closes,opposed_free_samples=len(free),
        xy_shift_mm=1000*math.dist(point(records[0])[:2],point(records[-1])[:2]),
        table_only_after_free=bool(free and end and free[-1]['time']<end[0]['time']),
        tail_s=end[-1]['time']-end[0]['time'] if end else None,
        withdraw_delta_mm=[1000*(b-a) for a,b in zip(end[0]['tcp'],end[-1]['tcp'])] if end else None,
        observations=rows)

if __name__=='__main__':print(json.dumps(summary(Path(sys.argv[1])),indent=2))
