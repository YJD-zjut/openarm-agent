"""Offline only: exact wires and identical image sequences. No model feedback."""
from pathlib import Path
import sys,json,hashlib,collections

def audit(p):
    def digest(data):return hashlib.sha256(data).hexdigest()
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    step=None;steps=collections.defaultdict(list)
    for r in events:
        if r['kind']=='dispatch':step=r['execution']
        if r['kind']=='preflight':
            t=r['turn']
            if not (p/f'{t}.response').exists():continue
            b=(p/f'{t}.wire').read_bytes()
            assert r['wire']==digest(b)
            msg=json.loads((p/f'{t}.response').read_bytes())
            called=[x['function'] for x in msg['choices'][0]['message'].get('tool_calls',[])]
            if not called or any(c['name']!='sensor_history' for c in called):continue
            m=json.loads(b)['messages']
            imgs=[digest(i['image_url']['url'].encode()) for x in m if isinstance(x['content'],list) for i in x['content'] if i['type']=='image_url']
            steps[step].append(dict(t=t,wire=digest(b),images=tuple(imgs),calls=json.dumps(called,sort_keys=True),total=msg['usage']['total_tokens']))
    out=[]
    for k,rows in steps.items():
        grouped=collections.defaultdict(list)
        for x in rows:grouped[x['images'],x['calls']].append(x['t'])
        out.append(dict(after_dispatch=k,turns=[x['t'] for x in rows],tokens=sum(x['total'] for x in rows),unique_wires=len(set(x['wire'] for x in rows)),same_image_sequence_and_calls=[v for v in grouped.values() if len(v)>1]))
    return out
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]))))
