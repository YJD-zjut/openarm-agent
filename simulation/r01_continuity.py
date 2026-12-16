"""Offline sensitivity only. Physical contact association is not semantic identity."""
import itertools
from pathlib import Path
from r01_reconcile import load,verify


def assess(rows):
    seen=False
    gaps=[]
    missing=0
    for action, samples in rows:
        for contact in samples:
            if contact:
                if missing:gaps.append((action,missing))
                missing=0
                seen=True
            elif seen:
                missing+=1
    return gaps


def report(folder):
    h,w,t=load(folder)
    verify(h,w,t)
    rows=[(r['action'],[bool(c) for _,_,_,c in r['samples'][:-1]]) for r in w]
    gaps=assess(rows)
    print(folder.name,'recontact',gaps,'carry_empty',sum(v.count(False) for a,v in rows if a=='carry'))


if __name__=='__main__':
    import sys
    assert assess([('close',[True]),('carry',[False]*25+[True])])==[('carry',25)]
    assert not assess([('close',[False,True]),('carry',[True])])
    for folder in sorted(Path(sys.argv[1]).iterdir()):
        report(folder)
