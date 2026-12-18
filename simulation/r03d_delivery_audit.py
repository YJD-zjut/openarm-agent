"""Identify the actual prompt at decision time. No inference from previous turns."""
import json,sys
from pathlib import Path
from r02_pack import restore

def inspect(tag):
    p=Path("r03c_data")/tag
    restore(p,None)
    result=[]
    for f in sorted(p.glob("*.wire.refs"),key=lambda x:int(x.name.split('.')[0])):
        turn=int(f.name.split('.')[0])
        messages=json.loads(f.read_bytes())['messages']
        m=json.loads((p/f'{turn}.response').read_bytes())['choices'][0]['message']
        refs=[]
        direct=[]
        for msg in messages:
            s=msg.get('content')
            if msg['role']=='tool':
                r=json.loads(s)
                if 'prediction' in r:direct.append([r['ref'],r['prediction']['peak']])
            if msg['role']=='user' and isinstance(s,str) and s.startswith('Historical references '):
                for r in json.JSONDecoder().raw_decode(s.partition('record. ')[2])[0]:
                    if 'sampled_preview_only' in r:
                        x=r['sampled_preview_only']
                        refs.append([r['ref'],x['same_capture'],x['peak']])
        calls=[t['function'] for t in m.get('tool_calls') or []]
        result.append(dict(turn=turn,retained=refs,explicit=direct,tools=[v['name'] for v in calls]))
    return result
if __name__=='__main__':print(json.dumps({k:inspect(k) for k in sys.argv[1:]},indent=2))
