"""Offline counterexamples against actual Scope classifier, no simulator."""
from types import SimpleNamespace as NS
import numpy as np
from r01_scope import Scope, REV

def fixture():
    s=Scope.__new__(Scope)
    s.parts={1:'finger'}
    s.m=NS(geom_bodyid=[0,1,2,3],body_jntnum=[0,0,1,1],
           jnt_type=[0],body_jntadr=[0,0,0,0])
    s.seen=set()
    s.block=False
    s.bound=None
    s.width=25
    s.d=NS(time=0)
    s.begin(('test',REV),'close',[0,0,0],0)
    return s

def contact(s,body=None,offset=.01):
    records=[] if body is None else [NS(geom1=1,geom2=body,pos=np.array([offset,0.,0.]))]
    return s.contacts(NS(ncon=len(records),contact=records),[])

for who in [2,3]:
    s=fixture()
    assert contact(s,who)==[(1,'local')]
    assert contact(s,5-who)==[(1,None)]
    print('identical contact position; first wins:',who,'other denied')
s=fixture()
assert contact(s,2,.04)==[(1,None)]
s=fixture()
assert contact(s,2)==[(1,'local')]
for _ in range(25):assert contact(s)==[]
s.begin(('next',REV),'carry',[0,0,0],1)
assert contact(s,2,.20)==[(1,'local')]
print('after 25 empty scans, same ID at 200mm remains local (synthetic; distance alone cannot prove loss during carry)')
