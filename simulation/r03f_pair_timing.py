"""Temporal precedence only. Never infer identical state from similar tool names."""
import json,sys
from r03f_free import RETAINED
from r03f_evidence import events,root
from r03f_history_delivery import check
def describe(tag):
    base=RETAINED[tag]
    d=check(tag)
    first=d['turns'][0][0] if d['turns'] else None
    def timeline(k):
        log=events(k)
        t=0
        physical=[]
        for e in log:
            if e['kind']=='preflight':t=e['turn']
            if e['kind']=='dispatch':physical.append((t,e['cmd']))
        return physical
    a,b=timeline(base),timeline(tag)
    def calls(k,t):
        msg=json.loads((root/k/f'{t}.response').read_bytes())['choices'][0]['message']
        return [x['function']['name'] for x in msg.get('tool_calls') or []]
    diff=next((t for t in range(1,d['accepted']+1) if calls(tag,t)!=calls(base,t)),None)
    return dict(tag=tag,base=base,first_history=first,first_name_difference=diff,
                first_write_turn=[v[0][0] if v else None for v in (a,b)],
                same_first_command=a[0][1]==b[0][1] if a and b else None,
                writes_before_history=sum(t<first for t,_ in b) if first else None)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for arg in sys.argv[1:]:print(json.dumps(describe(arg)))
