"""Snapshot audit metadata for fixed Panda submissions. No writable archive extraction."""
from pathlib import Path
import json,os,sys,tarfile
from .effects import read
from rua_r07bm.cross import ledger,rows
from rua_r07m.panda import sha


def inspect(folder, supplement):
    name,b,manifest,reg,ev,history=ledger(folder.name,folder)
    main=folder/'originals.sha256'
    expected=dict((n,h)for h,n in (x.split(maxsplit=1)for x in main.read_text().splitlines()))
    assert len(expected)==manifest['originals']
    trace={}
    if supplement:
        key=name+'/evaluation/trace.jsonl'
        with tarfile.open(folder.parent/'R08S011'/'traces.tar.xz') as tar:
            assert len(tar.getmembers())==3
            member,=[m for m in tar if m.name==key]
            data=tar.extractfile(member).read()
            assert sha(data)==expected[key] and key in manifest['missing']
            trace=dict(key=key,sha=sha(data),steps=len(data.splitlines()))
    control=rows(b['control/audit.jsonl'])
    return dict(run=name,code=reg['code'],source=reg['source'],manifest=manifest,supplement=trace,
            events={k:len(v)for k,v in ev.items()},task=reg.get('task'),
            end=history[-1],last_detail=control[-1]['receipt'],
            commands=[dict(end=o['end'],start=o['start'],cmd=o['cmd'],action=o['action'],
                           status=o['receipt']['status'],first=o['receipt']['first'],
                           error=o['error'],detected=o['errors'][:2]) for o in control],
            answers=[x['text']for x in ev['answer']])


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    for d in sys.argv[1:]:
        root=Path(d)
        result=inspect(root,root.name in {'R08S011','R08T005','R08T006'})
        (out/(root.name+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
        print(root.name,result['manifest']['count'],len(result['commands']),result['source'],
              result['end']['unknown'],result['end']['locked'],flush=True)
