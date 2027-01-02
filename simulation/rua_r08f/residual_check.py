"""F273. Sealed, offline, no model calls, no controller."""
from copy import deepcopy
from pathlib import Path
import json
from .approach_review import check,lines,run_dir,sealed
from .archived_reads import audit
from .notebook_audit import interrupted_stop


def verify(tag='SF270'):
    d=run_dir(tag)
    fixed=sealed(d,Path('rua_r08f')/tag[1:])
    ev=lines(fixed(next(d.glob('?'*32+'.jsonl')).name))
    op=lines(fixed('control/audit.jsonl'))
    job=sealed(Path('runs/r08-jobs')/('R08'+tag),Path('rua_r08f')/tag[1:])
    info=json.loads(job('researcher-stop.json').read_bytes())
    i=next(i for i,r in enumerate(ev) if r['id']==info['last_event'])
    interrupted_stop(ev,op,i,info)
    fail=[]
    for name in ['known','segment','author','call','dispatched','returned']:
        es,ops=deepcopy(ev),deepcopy(op)
        if name=='known':es[-1]['unknown']=True
        if name=='segment':ops[-1]['end']-=1
        if name=='author':next(e for e in es if e['kind']=='isolated')['receipt']['components'][-1]['call_id']='late'
        if name=='call':next(e for e in es if e['kind']=='runtime_call')['cid']='stale'
        if name=='dispatched':next(e for e in es if e['kind']=='dispatch')['execution']='other'
        if name=='returned':next(e for e in es if e['kind']=='g2_result' and e.get('execution'))['status']='not_started'
        try:interrupted_stop(es,ops,i,info)
        except ValueError:fail.append(name)
    check(len(fail)==6,'mutation not detected')
    return dict(projection=audit(tag,capture_identity=True),rejected_mutations=fail,
                unknown_regression=audit('SF261',capture_identity=True)['wires'])


if __name__=='__main__':print(json.dumps(verify(),indent=1))
