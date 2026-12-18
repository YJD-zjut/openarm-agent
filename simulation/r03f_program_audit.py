"""Check what the model actually saw, not just tool dispatch counters."""
import json,sys
from r03f_evidence import root,events

def report(tag):
    d=root/tag
    events(tag)
    turns=sorted(d.glob('*.response'),key=lambda f:int(f.stem))
    for p in turns:
        i=int(p.stem)
        msg=json.loads(p.read_bytes())['choices'][0]['message']
        for c in msg.get('tool_calls') or []:
            if c['function']['name']!='workspace':continue
            a=json.loads(c['function']['arguments'])
            w=d/f'{i+1}.wire.refs'
            if not w.exists():
                print(tag,i,'no next request')
                continue
            items=[x for x in json.loads(w.read_bytes())['messages'] if x.get('tool_call_id')==c['id']]
            if not items:
                print(tag,i,'not found in next request')
                continue
            r=json.loads(items[-1]['content'])
            print(tag,i,a.get('key'),r['status'],len(r.get('components',[])),
                  'dispatched',r.get('dispatched_executions'),'feedback_bytes',len(items[-1]['content'].encode()))
if __name__=='__main__':
    for tag in sys.argv[1:]:report(tag)
