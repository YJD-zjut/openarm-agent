"""Offline paired command-clock audit. Do not compare wall-clock identity as physics."""
import hashlib,json
from pathlib import Path


def read(root):
    def lines(p):
        return list(map(json.loads,(root/p).read_bytes().splitlines()))
    h={}
    clocks=lines('clock.jsonl')
    inputs=[r for r in clocks if r['kind']=='input']
    if [r['step'] for r in inputs]!=list(range(11,31)):
        raise ValueError('missing input')
    spans=[]
    for i in (0,10):
        a,b=inputs[i],inputs[i+9]
        spans.append(dict(first=a['step'],last=b['step'],wall_s=(b['ns']-a['ns'])/1e9,
                          sim_s=b['sim']-a['sim'],first_lateness_s=(a['ns']-a['due_ns'])/1e9))
    physics={}
    for name in ['trace','pairs','a11']:
        file='evaluation/'+name+'.jsonl'
        h[file]=hashlib.sha256((root/file).read_bytes()).hexdigest()
        rows=lines(file)
        if name!='trace':
            for row in rows:
                key=row['key'] if name=='a11' else row[0]
                if '/' in key[0]:
                    key[0]=key[0].split('/',1)[1]
        physics[name]=rows
    return dict(run=root.name,clock=clocks,files=h,spans=spans),physics


if __name__=='__main__':
    import sys
    a,b=[read(Path(p)) for p in sys.argv[1:]]
    print(json.dumps(dict(original=a[0],candidate=b[0],
        equal_except_execution_session={k:a[1][k]==b[1][k] for k in a[1]},
        byte_equal_trace=a[0]['files']['evaluation/trace.jsonl']==b[0]['files']['evaluation/trace.jsonl']),indent=2))
