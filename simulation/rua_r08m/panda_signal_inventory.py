"""Authenticate source bytes, dump only outline of actual records for analysis."""
from pathlib import Path
import os,sys,json
from .motion_inventory import verify
from .panda_motion import source
from rua_r07bm.cross import ledger, rows

if __name__=='__main__':
    result={}
    for arg in sys.argv[1:]:
        root=Path(arg)
        if root.name.startswith('R08S'):
            name,raw,manifest,reg,ev,history=ledger(root.name,root)
            ops=rows(raw['control/audit.jsonl'])
            result[root.name]=dict(run=name,manifest=manifest,version=reg['code'],task=reg['task'])
        else:
            inv=verify(root)
            run,expected,ev,history=source(root)
            ops=rows((run/'control/audit.jsonl').read_bytes())
            result[root.name]=dict(run=run.name,manifest=inv)
        result[root.name].update(events={k:len(v)for k,v in ev.items()},
                                last=history[-1],last_control=ops[-1]['receipt'],
                                samples=[len(o['samples']) for o in ops])
        print(root.name,len(ops),len(history),history[-1]['kind'],flush=True)
        path=Path(os.environ['R04_OUTPUT'])/'coverage.json'
        path.write_text(json.dumps(result,indent=2))
