"""Independent stdlib reconstruction of Scientist's compact original wires."""
import hashlib
import json
import os
import re
import sys
import tarfile
from pathlib import Path


def main():
    path=Path(sys.argv[1]);result={}
    with tarfile.open(path) as tar:
        members=tar.getmembers()
        assert len({m.name for m in members})==len(members), 'duplicate member'
        assert all(m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts for m in members)
        raw={m.name:tar.extractfile(m).read() for m in members}
    token=re.compile(rb'@R02PNG([0-9a-f]{64})@')
    for case,expected in [('S001',69),('S002',28),('S003',25)]:
        manifest=json.loads(raw[case+'/files.json'])
        verified={};missing=[];wires={};replies={}
        for name,digest in manifest.items():
            key=case+'/'+name
            if key in raw:
                data=raw[key]
            elif key+'.refs' in raw:
                data=token.sub(lambda m:raw[m[1].decode()+'.b64'],raw[key+'.refs'])
                assert not token.search(data)
            else:
                missing.append(name);continue
            assert hashlib.sha256(data).hexdigest()==digest,(case,name)
            verified[name]=digest
            if name.endswith('.wire'):wires[int(name.split('.')[0])]=json.loads(data)
            if name.endswith('.response'):replies[int(name.split('.')[0])]=json.loads(data)
        assert set(wires)==set(replies)==set(range(1,expected+1)),case
        usage={key:sum(r['usage'][key] for r in replies.values()) for key in ('prompt_tokens','completion_tokens','total_tokens')}
        assert usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens']
        task_presence={}
        for turn,wire in wires.items():
            task_presence[turn]=[m['content'] for m in wire['messages'] if m['role']=='user' and isinstance(m['content'],str) and m['content'].startswith('Now pick up the yellow')]
        result[case]=dict(verified_files=len(verified),missing=missing,requests=len(wires),usage=usage,
                         actual_yellow_followup_by_turn={k:v for k,v in task_presence.items() if k>=23},
                         final_message=replies[expected]['choices'][0]['message'],
                         scope='Hash-verified original wire/response and included files only; no simulation or physical score recomputation.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:dict(verified=v['verified_files'],missing=len(v['missing']),requests=v['requests'],usage=v['usage']) for k,v in result.items()},indent=2))


if __name__=='__main__':main()
