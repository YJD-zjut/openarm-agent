"""Temporary module overlays for R07-C. No service, simulator or policy execution.

Use Scientist's real final reader and region implementations unchanged, and
the new opt-in provenance capture before the live reader. Never change a
shared branch or enter the controller.
"""
from contextlib import chdir
from hashlib import sha256
import importlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
import sys

import numpy as np

from rua_r07bm.joint import stage,git,OUT,SRC,Joint


PIN='81de53a117c0fbcd71e09912566aaf52ecb79821'
FROZEN=['rua_r05/run','rua_r06/signal','rua_r06/draft_trace','rua_r07c/region','rua_r07c/flash',
        'rua_r07c/test_region','rua_r07c/test_gallery_contract','rua_r07c/test_history',
        'rua_r07cm/gallery']


def install(root):
    report=stage(root)
    report['scientist_C']=PIN
    for name in FROZEN:
        path=root/(name+'.py')
        path.parent.mkdir(exist_ok=True)
        assert not path.is_symlink()
        data=git('show',PIN+':simulation/'+name+'.py')
        path.write_bytes(data)
        report['overlay'][name+'.py']=sha256(data).hexdigest()
    # This package was already imported by "python -m". Use the overlay's
    # gallery and retain the monitor's other modules.
    import rua_r07cm
    rua_r07cm.__path__.insert(0,str(root/'rua_r07cm'))
    for name in FROZEN:
        m=importlib.import_module(name.replace('/','.'))
        assert Path(m.__file__)==root/(name+'.py'),m.__file__
    for name in ['reader','changes','test_read']:
        a,b=(git('rev-parse',ref+':simulation/rua_r07bm/'+name+'.py') for ref in ('711c73f2',PIN))
        assert a==b
    assert git('rev-parse',PIN+':simulation/rua_r06/latest.py')==git(
        'rev-parse','711c73f2:simulation/rua_r06/latest.py')
    return report


class C(unittest.TestCase):
    def test_openarm(self):
        from rua_r06m.continuation import Single,Pair
        from .focus import FocusHistory,SeparatePreparation,SpatialReader
        from rua_r07bm.reader import MotionHistory,Reader
        for body in Single,Pair:
            before,after=(type('Observe',(r,body),{})(task='generic',semantic_port=19338,professional=Mock())
                          for r in (MotionHistory,FocusHistory))
            a,prev,g,b=before.setup()
            x,now,h,y=after.setup()
            self.assertEqual((a,g,b),(x,h,y))
            self.assertEqual(before.writes,after.writes)
            self.assertEqual(prev[:-2],now[:-2])
            for old,new in zip(prev[-2:],now[-2:],strict=True):
                p,q=old['function'],new['function']
                self.assertEqual(p['name'],q['name'])
                self.assertEqual(p['parameters']['required'],q['parameters']['required'])
                self.assertEqual(p['parameters']['properties'].items() <= q['parameters']['properties'].items(),True)
            self.assertIs(after._reader_type({}),Reader)
            self.assertIs(after._reader_type(dict(prefetch=True)),SeparatePreparation)
            self.assertIs(after._reader_type(dict(prepare_spatial=True)),SpatialReader)
            self.assertEqual(after._read_options({}),{})
            self.assertRaises(ValueError,after._read_options,dict(description=' '))
            self.assertRaises(ValueError,after._reader_type,dict(prepare_spatial='false'))

    def test_region_depth_discontinuity(self):
        from rua_r07c.region import RegionRead
        from rua_r07b.test_spatial import Echo,hand
        from rua_r07b.spatial import SpatialRead
        from .provenance import SensorProvenance
        from .gallery import HistoryGallery
        from .coverage import WindowCoverage
        from rua_r06.latest import Latest
        # Two same-colour surfaces with no common depth even *inside* a
        # one-pixel erosion. The between-depth interval is unobserved.
        class Combined(SensorProvenance,WindowCoverage,HistoryGallery,RegionRead,SpatialRead,Latest,Echo):
            pass
        s=Combined()
        s.unknown=False
        s.log=SimpleNamespace(inflight=False)
        s.snapshot=dict(snapshot_id='a',state_id='s')
        s.current=lambda:dict(id='s',time=1)
        rgb=np.zeros((24,30,3),dtype=np.uint8)
        rgb[4:20,3:27]=[235,190,23]
        z=np.ones((24,30))
        z[4:20,3:15]=.50
        z[4:20,15:27]=.75
        k=np.array([[150.,0.,8.],[0.,150.,10.],[0.,0.,1.]])
        s.arm=SimpleNamespace(data=dict(hand=json.dumps(hand()),cam=rgb,cam_z=z,cam_K=k,cam_T=np.eye(4)))
        req=dict(status='read',query=dict(camera='cam',snapshot_id='a',x=8,y=10),world_m=[0.,0.,.5],
                 state_id='s',measured_sim_s=1)
        merged=s.feedback('u',req)['visible_region']
        self.assertFalse(merged['clipped_by_frame'] or merged['seed_on_rim'])
        self.assertEqual([p[2] for p in merged['inner_world_min_max_m']],[.5,.75])
        rgb[4:20,15]=0
        split=s.feedback('v',req)['visible_region']
        self.assertEqual([p[2] for p in split['inner_world_min_max_m']],[.5,.5])
        self.assertNotIn('visible_region',s.feedback('stale',dict(req,state_id='z')))
        self.assertIn('unknown',s.feedback('wrong',dict(req,measured_sim_s=0.))['visible_region'])
        s.unknown=True
        self.assertIs(s.feedback('held',req),req)
        (OUT/'two_visible_planes.json').write_text(json.dumps(dict(merged=merged,one_column_gap=split,
            inputs='16x24 same coloured visible patch at Z=0.50 and 0.75; erase one column in RGB only',
            interpretation='A colour extent cannot identify one object or the absent depths in between.'),
            indent=2,allow_nan=False))

    def test_passive_capture_against_unmodified_scientist(self):
        from .check_sources import compare
        from .panda_region import subset
        run,raw,manifest,reg,ev,_=subset('R07S210','de06d4ae')
        with TemporaryDirectory() as work:
            a,b=[compare(run,ev,raw,Path(work),flag,'R07S210') for flag in (False,True)]
        self.assertEqual(a['reply'],b['reply'])
        self.assertEqual([a['attributed'],b['attributed']],[6,17])

    def test_tamper_retrospective_reference(self):
        from .focus import SpatialReader,location
        import shutil
        root=SRC/'runs'/(OUT.parent/'M05-R07CL2/run').read_text().strip()
        rows=[json.loads(x) for x in (root/'stream.jsonl').read_bytes().splitlines()]
        rows=[rows[i] for i in (0,5,34)]
        with TemporaryDirectory() as work:
            p=Path(work)/root.name
            (p/'stream').mkdir(parents=True)
            for r in rows:shutil.copyfile(root/'stream'/r['file'],p/'stream'/r['file'])
            (p/'stream.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
            def project(reader):
                return location(reader,dict(revision=1,x=338,y=378))
            x=SpatialReader(p,rows[0]['reference'],('d415',),'d415',None,'change',None,None,False)
            try:
                answer=x.read(35,None,project=project)
                self.assertEqual(answer['selected_revision'],6)
                self.assertIsNone(answer['authorization'])
                self.assertIsNone(answer['producer_task'])
                (p/'stream'/rows[0]['file']).write_bytes(b'changed')
                self.assertRaises(ValueError,x.read,35,None,project=project)
                self.assertIn('error',x.read(35,None,project=project))
            finally:x.close()


def main():
    home=Path.home()
    suites=['rua_r07c.test_region','rua_r07c.test_history','rua_r07c.test_gallery_contract',
            'rua_r07b.test_spatial','rua_r05.test_world_delta','rua_r07.test_pair','rua_r07m.test_pull',
            'rua_r06.test_latest','rua_r06.test_note_batch','rua_r07bm.test_read']
    with TemporaryDirectory() as tmp:
        with chdir(home/'evorua-sim-runtime/R05M-sources/R01/a0'):
            report=install(Path(tmp))
            suite=unittest.defaultTestLoader.loadTestsFromNames(suites)
        for subject in (Joint,C):
            suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(subject))
        with chdir(home/'evorua-r07-monitor/simulation'):
            status=unittest.TextTestRunner(verbosity=2).run(suite)
        report.update(suites=suites,ran=status.testsRun,skipped=len(status.skipped),
                      passed=status.wasSuccessful(),writes_to_shared_tree=0)
        (OUT/'integration.json').write_text(json.dumps(report,indent=2))
        if not status.wasSuccessful() or status.skipped:raise SystemExit(1)


if __name__=='__main__':
    main()
