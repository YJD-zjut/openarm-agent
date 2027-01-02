"""F349. Read only the already-closed F348 run. No simulator instance."""
from hashlib import sha256
from types import SimpleNamespace as NS
from pathlib import Path
import os,json
from .finger_pair import alternative,source,summarize


def audit():
    here=Path(__file__).parent/'F348'
    for line in (here/'originals.sha256').read_text().splitlines():
        digest,p=line.split('  ',1)
        assert sha256(Path(p).read_bytes()).hexdigest()==digest
    root=json.loads((here/'origin.json').read_text())
    job=Path(os.environ['R04_OUTPUT'])
    assert root['job']=='R08OF348' and job.name=='R08OF349'
    r=Path('runs')/root['run']
    def read(k):
        return json.loads((r/(k+'.json')).read_bytes())
    ops=read('operations')
    trace=list(map(json.loads,(r/'runtime.jsonl').read_text().splitlines()))
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished'] and not trace[-1]['isolated']
    assert not any(o.get('execution_unknown') or o.get('halted') for o in ops)
    pack,prior,chosen=alternative(source('336'),0)
    assert pack[1].name==root['source']
    wait=sum(v['ticks'] for v in trace if v['event']=='idle_finished')
    s=NS(run=r,ops=ops,locked=False,stages=read('stages'))
    ev=read('events')
    a=ops[-1]
    changed=dict(verified_offline=True,status=a['status'],reason=a.get('reason'),stages=a['stages'])
    v=summarize(job,s,ev,wait,changed,pack,prior,chosen)
    shot=a['alignment']['snapshot_id']
    v.update(reanalyzed=root['job'],source_code=(Path('runs/r08-jobs')/root['job']/'code').read_text().strip(),
             stopped_at=changed,wrist=read(shot+'.surfaces')['d435'],new_integrations=0)
    return v


if __name__=='__main__':
    assert __debug__
    print(json.dumps(audit(),indent=1,allow_nan=False))
