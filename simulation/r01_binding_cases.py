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

# Synthetic mm coordinates. Candidate center at origin; actual closing plane
# translated along a long face. Not a Panda reach / force / stability claim.
for dx in (0,45):
    s=fixture()
    pair=[NS(geom1=1,geom2=2,pos=np.array([dx,y,0.])/1000) for y in (-15,15)]
    assert all(abs(c.pos[0])<.060 and abs(c.pos[1])<.039 for c in pair)
    result=s.contacts(NS(ncon=2,contact=pair),[])
    print('120x30 mm rectangle, closing plane offset mm',dx,result)
    assert all((obj=='local')==(dx==0) for _,obj in result)

# Same observables until first contact, opposing task assignment.
# Assignment lives in the test evaluator, never the classifier.
for desired in (2,3):
    s=fixture()
    assert contact(s,2)==[(1,'local')]
    print('accepted first contact, evaluator desired body match:',desired==2)

# A declared separation in the fixture does not change old classifier state.
# Shadow only: a break in carry revokes continuity evidence, not a new grant.
def continuity(samples):
    seen=lost=False
    for action,hit in samples:
        if action=='carry' and seen and not hit:lost=True
        if hit:seen=True
    return 'unverified' if lost or not seen else 'contact_history_only'

prefix=[('close',True),('close',False),('close',True)]
assert continuity(prefix+[('carry',True)])=='contact_history_only'
for new in (2,3):
    s=fixture()
    assert contact(s,2)==[(1,'local')]
    s.begin(('carry',REV),'carry',[0,0,0],1)
    assert not contact(s)
    observed=contact(s,new)
    assert (observed[0][1]=='local')==(new==2)
    assert continuity(prefix+[('carry',False),('carry',True)])=='unverified'
    print('carry separation then recontact',new,observed,'shadow unverified')
