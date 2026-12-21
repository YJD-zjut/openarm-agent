"""Source-level fault injection. Stubbed actuators, zero model/physical execution."""
import ast
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
import uuid


ROOT=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources/7d5aa92'
scope=dict(deepcopy=deepcopy,time=time,uuid=uuid,view=lambda _:dict(content=[]))
source=(ROOT/'r03c.py').read_text()
tree=ast.parse(source)
original=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Workspace')
method=next(n for n in original.body if isinstance(n,ast.FunctionDef) and n.name=='actor')


class Logger:
    inflight=None
    obs='observed'
    def decide(self,*args):return 'decision'


class Parent:
    def actor(self,cid,name,args):
        self.moves+=int(name=='move')
        if self.case=='unknown':
            self.unknown=True
            return dict(status='unknown',execution=cid)
        if name=='observe':return dict(status='read',snapshot_id='s',body=self.current())
        return dict(status='motion_completed',execution=cid)
    def feedback(self,cid,result):return result


scope['Parent']=Parent
isolated=ast.ClassDef(name='Session',bases=[ast.Name(id='Parent',ctx=ast.Load())],keywords=[],body=[method],decorator_list=[])
exec(compile(ast.fix_missing_locations(ast.Module(body=[isolated],type_ignores=[])),str(ROOT/'r03c.py'),'exec'),scope)
ws=ast.parse((ROOT/'r04_workspace.py').read_text())
function=next(n for n in ws.body if isinstance(n,ast.FunctionDef) and n.name=='composition_feedback')
exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),str(ROOT/'r04_workspace.py'),'exec'),scope)
fix=scope['composition_feedback']


def fixture(case):
    s=scope['Session']()
    s.diagnostic=s.unknown=s.readonly=False
    s.case=case
    s.moves=0
    s.seen=set()
    s.log=Logger()
    s.model_tools=[dict(function=dict(name=n)) for n in ('move','observe','follow_plan')]
    s.arm=SimpleNamespace(wait_seconds=0)
    s.deadline=float('inf')
    s.source='self'
    s.event=lambda *a,**k:None
    s.current=lambda:dict(id='current',locked=False)
    s.feedback=lambda cid,result:fix(result)
    def follow(args,invoke):
        if case=='no_dispatch':raise ValueError('before dispatch')
        if case=='observe_error':
            invoke('observe',{})
            raise ValueError('after observe')
        child=invoke('move',dict(intent='test'))
        if case=='completed':return child
        raise ValueError('after child')
    s.follow=follow
    return s


class Independent(unittest.TestCase):
    def test_partial_after_move(self):
        s=fixture('after')
        r=s.actor('outer','follow_plan',{})
        self.assertEqual(s.moves,1)
        self.assertEqual(r['status'],'partial')
        self.assertEqual(r['output']['error'],'after child')
        self.assertEqual(r['executed_components'][0]['execution'],r['components'][0]['execution'])
        self.assertIsNot(r['executed_components'][0],r['components'][0])
        self.assertEqual(len(r['components']),1)
        self.assertRaisesRegex(RuntimeError,'unconfirmed',s.actor,'outer','follow_plan',{})

    def test_unexecuted_error(self):
        for case,status in (('no_dispatch','not_started'),('observe_error','read'),('completed','motion_completed')):
            with self.subTest(case=case):
                s=fixture(case)
                result=s.actor('outer','follow_plan',{})
                self.assertEqual(result['status'],status)
                self.assertEqual(bool(result.get('executed_components')),case=='completed')

    def test_unknown_isolation(self):
        s=fixture('unknown')
        with self.assertRaisesRegex(ValueError,'after child'):
            s.actor('outer','follow_plan',{})
        self.assertTrue(s.unknown)
        self.assertRaisesRegex(RuntimeError,'unconfirmed',s.actor,'next','follow_plan',{})

    def test_no_status_promotion(self):
        for state in ('unknown','interrupted','partial'):
            r=dict(status=state,components=[dict(execution='e',status='unknown')],output=dict(error='x'))
            self.assertEqual(fix(r)['status'],state)


if __name__=='__main__':
    for name in ('r03c.py','r04_workspace.py','r04_route.py'):
        print(name,hashlib.sha256((ROOT/name).read_bytes()).hexdigest())
    unittest.main()
