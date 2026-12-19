"""Synthetic read-only Panda tests. No physics steps, writes or model calls."""
from contextlib import redirect_stdout
import io,runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import r03g_delegate as g
from r03g2_test import fake,START

if not __debug__:
    raise RuntimeError('assertions required')


def track():
    cmd=dict(xyz=[0,0,.2],quat=[0,0,0,1])
    for name,offset,start,end in [('rotation',0.,.08,.04),('regression',0.,.08,.11),
                                  ('translation',.02,0.,0.)]:
        body=dict(status='confirmed',locked=False,contact_checks=dict(empty=True),
                  eef=[offset,0,.2],quat=[0,0,np.sin(start/2),np.cos(start/2)],id=0)
        session=SimpleNamespace(g2=True,current=lambda:body,unknown=False)
        calls=[]
        def invoke(tool,a):
            assert tool=='move' and a['xyz_m']==cmd['xyz']
            calls.append(a)
            if len(calls)==2:
                return dict(status='interrupted')
            body.update(id=1,eef=cmd['xyz'],quat=[0,0,np.sin(end/2),np.cos(end/2)])
            return dict(status='partial',resolved=cmd,permission='new_check',body=dict(body))
        result=g.track(session,cmd,invoke)
        if name=='regression':
            assert len(calls)==1
        print(name,len(calls),result['status'])


def carry():
    with redirect_stdout(io.StringIO()):
        src=runpy.run_path(str(Path(__file__).parents[1]/'rua_g/routes.py'))
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'rig.xml'
        src['rig'](path)
        def clear(pts,extent):
            with patch.object(g,'visible_clouds',return_value={'sensor':np.array(pts)}):
                r=g.scan(path,src['data'],[np.zeros(7),np.r_[.04,np.zeros(6)]],
                         src['lo'],np.array([extent,.01,.01]),0.,continuous=True,unbound=True)
            assert r['excluded']==0
            return r['clear']
        far=[.5,0,.2]
        assert clear([far],.01)
        assert not clear([[.02,0,.15]],.01)
        assert not clear([[.04,0,.15],far],.08)
        print('far clear; midpoint and distant decoy blocked; point inside load proxy:',
              clear([[0,0,.15],far],.01))


def lower():
    s=fake()
    st=dict(START,contact_checks=dict(empty=False,opposed_recent=True,supported=False))
    for quat in (START['quat'],[float(np.cos(.01)),float(np.sin(.01)),0,0]):
        cmd=s.prepare_motion('lower_until_support',dict(xyz_m=[0,0,.1],orientation=dict(quat_xyzw=quat)),st)[1]
        assert cmd['until_support'] and np.allclose(cmd['quat'],quat)
    print('explicit rotation round trip')
    for k in ['recall','move','lower_until_support','workspace','follow_plan']:
        f,=[t['function'] for t in s.model_tools if t['function']['name']==k]
        print(k, f['description'][:160])


if __name__=='__main__':
    track()
    lower()
    carry()
