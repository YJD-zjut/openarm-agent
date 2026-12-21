"""Pure response audit. Tools from replays are never dispatched."""
import hashlib,json,re,sys
from pathlib import Path
from rua_r04a.panda_files import archive
base,probe=map(Path,sys.argv[1:])
path=probe/'r03c_data/R04B201'
read=lambda f:json.loads(f.read_bytes())
dig=lambda b:hashlib.sha256(b).hexdigest()
files=read(path/'files.json')
seen=set()
notes=set()
for i in range(1,9):
    def raw(ext):
        b=(path/f'{i}.{ext}').read_bytes()
        if ext=='wire.refs':
            b=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(base/'r03c_data'/(m[1].decode()+'.b64')).read_bytes(),b)
        assert dig(b)==files[f'{i}.{ext.split(".")[0]}']
        return json.loads(b)
    w=raw('wire.refs');r=raw('response');info=read(path/f'{i}.json')
    src,mode=info['source'],info['mode']
    seen.add((src,mode))
    fs,n,wire,_=archive(base/'r03c_data'/f'R04S{src}')
    old=wire(n)
    if mode in ('original','room'):
        assert w['messages']==old['messages']
    else:
        msg=w['messages'][0]
        prior=old['messages'][0]
        assert msg['content'].startswith(prior['content'])
        notes.add(msg['content'][len(prior['content']):])
        assert w['messages'][1:]==old['messages'][1:]
    u=r['usage']
    cap=32768-8-u['prompt_tokens'] if mode in ('room','both') else 4096
    assert dict(old,messages=w['messages'],max_tokens=cap)==w and cap==info['cap']
    assert u==info['usage'] and u['completion_tokens']<=cap
    c=r['choices'][0];calls=[a['function']['name'] for a in c['message'].get('tool_calls',[])]
    assert info['calls']==calls and info['finish']==c['finish_reason']
    print(src,mode,cap,u['prompt_tokens'],u['completion_tokens'],calls or 'answer')
assert len(seen)==8 and len(notes)==1
print(next(iter(notes)))
