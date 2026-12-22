import sys,json
from pathlib import Path
from hashlib import sha256
from rua_r05.signal_history import one,check

fork,a,b=map(Path,sys.argv[1:])
records=[]
for n,root,tag in [(67,a,'R05D082'),(23,b,'R05D083')]:
    wire=(root/f'{n}.wire').read_bytes()
    check(wire==(fork/f'{tag}.wire').read_bytes(),'original parity')
    def read(p):
        raw=p.read_bytes()
        v=json.loads(raw)
        msg=one(v['choices'])['message']
        return dict(model=v['model'],response_sha=sha256(raw).hexdigest(),usage=v['usage'],
            calls=[t['function'] for t in msg.get('tool_calls') or []],text=msg.get('content'))
    records.append(dict(root=root.name,tag=tag,turn=n,temperature=json.loads(wire)['temperature'],
        sha=sha256(wire).hexdigest(),parent=read(root/f'{n}.response'),repeat=read(fork/f'{tag}.response')))
print(json.dumps(records,indent=2))
