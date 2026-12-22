"""Check archived decisions without executing model-generated code."""
import json,sys
from pathlib import Path
from hashlib import sha256
from collections import Counter
from rua_r05.signal_history import check,one
from r01_v2_count import usage
manifest=json.loads(Path('rua_r05/protocol/R05D034-041.json').read_bytes())
orig,run=map(Path,sys.argv[1:])
table=[]
cost=Counter()
for m in manifest:
    name=m['tag']
    n=m['turn']
    row=json.loads((run/(name+'.json')).read_bytes())
    raw=(run/(name+'.wire')).read_bytes()
    reply=(run/(name+'.response')).read_bytes()
    check(all(row[k]==v for k,v in m.items()) and sha256(raw).hexdigest()==m['sha'] and
          sha256(reply).hexdigest()==row['response_sha'],'hash')
    earlier=(orig/f'{n}.wire').read_bytes()
    check(sha256(earlier).hexdigest()==m['parent'],'parent')
    if m['mode']=='base':check(raw==earlier,'original input')
    prior=(orig/f'{n}.response').read_bytes()
    cmd=one(one(json.loads(prior)['choices'])['message']['tool_calls'])['function']
    check(cmd['name']=='move','historical command')
    data=json.loads(reply)
    check(usage(m['prompt'],data,output_limit=m['limit'])==row['total'],'cost')
    c=one(data['choices'])
    check(c['message'].get('content')==row['text'] and c['message'].get('tool_calls')==row['calls']
          and c['finish_reason']==row['finish'],'response')
    cost[m['mode']]+=row['total']
    table.append(dict(**row,prior_command=cmd,prior_sha256=sha256(prior).hexdigest(),usage=data['usage']))
print(json.dumps(dict(rows=table,cost=cost),indent=2))
