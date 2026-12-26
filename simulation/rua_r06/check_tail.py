"""Fail-closed controls on a copy of the recorded unknown suffix."""
from pathlib import Path
from copy import deepcopy
from rua_r06.quarantine import lines,audit_tail
import sys


def run(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    worker=lines(root/'control/audit.jsonl')
    print('verified prefix',audit_tail(ledger,worker)['prefix_count'])
    for name in ('unknown_cleared','extra_dispatch','missing_effect','wrong_worker','duplicate_ack'):
        e=[dict(x) for x in ledger]
        w=worker[:-1]+[deepcopy(worker[-1])]
        if name=='unknown_cleared':e[-1]['unknown']=False
        if name=='extra_dispatch':e[-2]['kind']='dispatch'
        if name=='missing_effect':next(x for x in e if x['kind']=='effect')['kind']='missing'
        if name=='wrong_worker':w[-1]['receipt']['execution']='stale'
        if name=='duplicate_ack':e[-2]['kind']='unverified_ack'
        try:audit_tail(e,w)
        except ValueError as err:print(name,'rejected',err)
        else:raise AssertionError(name)


if __name__=='__main__':run(Path(sys.argv[1]))
