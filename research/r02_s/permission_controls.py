"""Independent algebra/protocol counterexamples. No physical integration."""
import argparse,ast,json,sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np

def run(sim):
    sys.path.insert(0,str(sim))
    from r01_bound import Bound
    grants=[('finger','local',a) for a in ('close','carry','release')]
    out=[]
    for name,action,node,obj,expected in [
      ('close_bound','close',14,'local',None),
      ('move_even_if_geometry_bound','move',14,'local','not_authorized'),
      ('close_unbound','close',14,None,'unbound'),
      ('arm_contact','close',8,'local','forbidden'),
      ('unknown_part','close',999,'local','part_unknown')]:
        b=Bound(name,'candidate',25,action,{14:'finger',8:'arm'},grants,[('arm',action)])
        r=b.record((name,'candidate'),(1,1),[(node,obj)])
        actual=None if r is None else r.reason
        assert actual==expected,(name,actual,expected)
        out.append(dict(control=name,reason=actual))
    # Run actual isolated Track class, not a rewritten approximation.
    tree=ast.parse((sim/'r01_a11_guard.py').read_text())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Track')
    ns={'np':np,'SIDE':{14:0,15:0,16:1,17:1}}
    exec(compile(ast.Module(body=[cls],type_ignores=[]),'actual Track','exec'),ns)
    Track=ns['Track']
    def snapshot(hits,rel=(0,0,0),links=(1,)):
        return dict(fingers=hits,objects={19:dict(links=list(links),rel=list(rel))})
    for action,expected in [('close',None),('move','unexpected contact')]:
        actual=Track().update(snapshot([(14,19,True)]),action,False)
        assert actual==expected
        out.append(dict(control='first_contact_'+action,reason=actual))
    t=Track();x=snapshot([(14,19,True),(16,19,True)])
    assert t.update(x,'close',False) is None
    assert t.update(x,'close',False) is None
    t.anchor=np.zeros(3)
    actual=t.update(snapshot([(14,19,True),(16,19,True)],rel=(.0081,0,0)),'carry',True)
    assert actual=='relative motion outside scope'
    out.append(dict(control='opposed_contact_8_1mm_relative_shift',reason=actual,interpretation='scope interruption, not physical drop proof'))
    return {'controls':out,'scope':'actual Bound and Track algebra only; no safety validation or new physical evidence'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('simulation',type=Path)
    print(json.dumps(run(p.parse_args().simulation),indent=2))
