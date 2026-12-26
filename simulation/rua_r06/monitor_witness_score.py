"""Offline score of developer monitor connections. No task success classifier."""
import json,sys,tempfile
from pathlib import Path
from rua_r06.reconcile import check,lines
from rua_r05.exchanges import panda
from r04b_watchdog import receipt
from rua_r06.quarantine import audit_tail


def score(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','unfinished')
    check(not any(e['kind']=='preflight' for e in ev),'not zero model')
    ops=lines(root/'control/audit.jsonl')
    setup,=[e for e in ev if e['kind']=='monitor_witness']
    dispatch=[e for e in ev if e['kind']=='dispatch']
    watched=[e for e in dispatch if 'watch_pixel' in e['cmd']]
    if ev[-1]['unknown']:
        return dict(setup=setup,quarantine=audit_tail(ev,ops),watch_dispatched=len(watched),
                    role='developer witness',task_success=None,supervision=None)
    linked=panda(ev,ops)
    outcome,=[e for e in ev if e['kind']=='monitor_witness_outcome']
    check(len(watched)==1,'watched dispatch')
    d=watched[0];a=next(x for x in ops if x['receipt']['execution']==d['execution'])
    check(a['start']==107 and a['action']=='carry','source boundary')
    check(outcome['result']['execution']==d['execution'],'outcome')
    # The original decoder expects the monitored row last. Use a temporary
    # exact copy, never truncate the original after a legitimate successor.
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);(base/'control').mkdir()
        (base/'control/audit.jsonl').write_text(json.dumps(a)+'\n')
        w=receipt(base,d['execution'],a['start'],a['end'])
    check(w==outcome['result']['monitor'],'actual monitor')
    reads=[e for e in ev if e['kind']=='monitor_witness_read']
    check(len(reads)==1 and reads[0]['result']['status']=='read','read opportunity')
    final=a['end46'];before=ops[ops.index(a)-1]['end46']
    return dict(setup=setup,role='developer witness',verified_operations=len(linked),
        command=d['cmd'],execution=d['execution'],start=a['start'],end=a['end'],
        status=outcome['result']['status'],reason=outcome['result'].get('reason'),monitor=w,
        tcp_actual_delta_m=[y-x for x,y in zip(before['eef'],final['eef'])],
        successors=[e for e in ev if e['kind']=='monitor_witness_successor'],
        current_read=True,terminal=ev[-1],task_success=None,supervision=None,
        scope='Original monitor receipt and OSC brake check reused. No autonomous selection, semantic event detection, task completion or arbitrary interrupt proof.')


if __name__=='__main__':print(json.dumps(score(Path(sys.argv[1])),indent=2,allow_nan=False))
