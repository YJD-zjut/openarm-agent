"""Offline wire/response integrity, conditions and non-dispatch reporting."""
import sys,json,hashlib
from pathlib import Path
from r01_v2_count import usage
out=[]
for d in sys.argv[1:]:
    root=Path(d)
    for row in json.load(open('rua_r05/protocol/'+root.name+'.json')):
        p=root/row['tag']
        report=json.loads(p.with_suffix('.json').read_bytes())
        raw=p.with_suffix('.wire').read_bytes()
        response=p.with_suffix('.response').read_bytes()
        if not (all(report[k]==v for k,v in row.items()) and
                hashlib.sha256(raw).hexdigest()==row['sha'] and
                hashlib.sha256(response).hexdigest()==report['response_sha']):
            raise ValueError('audit mismatch')
        w=json.loads(raw)
        r=json.loads(response)
        c,=r['choices']
        m=c['message']
        if not (usage(row['prompt'],r,output_limit=row['limit'])==report['total'] and
                w['max_tokens']==row['limit'] and c['finish_reason']==report['finish'] and
                m.get('content')==report['text'] and m.get('tool_calls')==report['calls']):
            raise ValueError('result mismatch')
        out.append(dict(tag=row['tag'],mode=row['mode'],total=report['total'],
                        finish=report['finish'],actions=[t['function'] for t in report['calls'] or []]))
print(json.dumps(dict(total=sum(i['total'] for i in out),rows=out),indent=2))
