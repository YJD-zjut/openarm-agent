"""Local import and interface checks only. Never installs the shared entry.

Run from simulation via isolated_job.py. Both pinned git object sets and the
legacy A0 views are local. No git checkout, service, arm, model or simulator.
"""
from contextlib import chdir
import hashlib
import json
import os
from pathlib import Path
from subprocess import check_output
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

SCI = "3a783e380c3ad19cddfbef4e903a7d301af2d871"
MON = "26c0eb468b253c076e9210a55e42c80f11dc2ad9"
OUT = Path(os.environ["R04_OUTPUT"])
SRC = Path(__file__).resolve().parents[1]


def git(*args):
    return check_output(["git", "-C", str(SRC.parent), *args])


def stage(root):
    head = git("rev-parse","HEAD").decode().strip()
    base = git("merge-base",head,SCI).decode().strip()
    paths = lambda a: set(git("diff","--name-only",base,a,"--","simulation").decode().splitlines())
    assert not paths(head) & paths(SCI)
    assert git("merge-base",head,MON).decode().strip()==MON
    # Copy only the modules needed to let the two regular Python packages
    # resolve local imports; keep the rest of the tree at its original pin.
    subjects = ["panda11","r03e_boxes","r03re_window","rua_r05/run","rua_r06/draft_trace",
                "rua_r07b/spatial","rua_r07b/test_spatial"]
    overlay = {}
    for name in subjects:
        mod = name+".py"
        path = root/mod
        path.parent.mkdir(exist_ok=True)
        body = git("cat-file","blob",SCI+":simulation/"+mod)
        path.write_bytes(body)
        overlay[mod]=hashlib.sha256(body).hexdigest()
    for p in (SRC/"rua_r05").glob("*.py"):
        if p.name!="run.py":
            (root/"rua_r05"/p.name).symlink_to(p)
    sys.path[:0]=[str(root),str(SRC/"rua_g2"),str(SRC.parent/"deploy/monitor")]
    return dict(monitor=head,scientist=SCI,base=base,overlay=overlay)


class Joint(unittest.TestCase):
    def test_single_and_pair_do_not_lose_tools(self):
        from rua_r06m.continuation import Single, Pair
        from rua_r07m.pull import PullReview
        from .reader import MotionHistory
        for body in Single, Pair:
            for parent in body, type("WithPull",(PullReview,body),{}):
                opt=type("ReaderAlso",(MotionHistory,parent),{})
                kw=dict(task="generic",semantic_port=12345)
                if parent is not body:
                    kw.update(review_client=Mock())
                original, enhanced=parent(**kw),opt(professional=Mock(),**kw)
                a, old, task, b = original.setup()
                x, new, instruction, y = enhanced.setup()
                self.assertEqual((a,task,b),(x,instruction,y))
                sim=SimpleNamespace(locked=False,stream=None,ops=[],run=OUT)
                before=original.tools_for(sim,old)
                after=enhanced.tools_for(sim,new)
                self.assertEqual(before,after[:-2])
                self.assertEqual([s["function"]["name"] for s in after[-2:]],
                                 ["index_motion_history","read_motion_index"])
                self.assertEqual(original.writes,enhanced.writes)
                self.assertEqual(enhanced.indices,{})
                print("same tools and writes",parent.__name__,len(before),len(after),flush=True)

    def test_writer_return_and_unknown_isolation(self):
        from .reader import MotionHistory
        from time import monotonic_ns
        class Original:
            def call(self,sim,tool,args,events):
                self.attempts+=1
                if args.get("throw"):
                    raise OSError("writer")
                if args.get("publication"):
                    sim.stream.log.append(dict(published_ns=monotonic_ns()))
                return args
        class WithIndex(MotionHistory,Original):
            pass
        body=WithIndex(professional=Mock())
        body.attempts=0
        for stream in [None,SimpleNamespace(),SimpleNamespace(log=[{}]),
                       SimpleNamespace(log=[dict(published_ns=None)])]:
            sim=SimpleNamespace(run=OUT,stream=stream)
            for r in (dict(status="completed"),dict(partial=True),dict(execution_unknown=True)):
                self.assertIs(body.call(sim,"write",r,{}),r)
        with self.assertRaises(OSError):
            body.call(sim,"write",dict(throw=True),{})
        self.assertEqual(body.attempts,13)
        self.assertFalse(body._capture_windows.calls)
        sim.stream=SimpleNamespace(log=[],reference="watch")
        body.call(sim,"write",dict(publication=True),{})
        [(a,b,task)]=body._capture_windows.calls[(OUT.name,"watch")]
        self.assertEqual(task["index"],0)
        self.assertLessEqual(a,sim.stream.log[-1]["published_ns"])
        self.assertGreater(b,sim.stream.log[-1]["published_ns"])

    def test_scientist_spatial_and_history_can_coexist(self):
        from rua_r07b.spatial import SpatialRead
        from rua_r05.test_world_delta import Candidate, setup
        from .addresses import ArchiveAddresses
        class Combined(ArchiveAddresses,SpatialRead,Candidate):
            pass
        current=setup(type("Current",(SpatialRead,Candidate),{}))
        self.assertEqual(setup(Combined).model_tools,current.model_tools)


def main():
    suites=["rua_r07b.test_spatial","rua_r05.test_world_delta","rua_r07.test_pair",
            "rua_r07m.test_pull","rua_r06.test_latest","rua_r06.test_note_batch",
            "rua_r07bm.test_read"]
    root=Path(os.environ["OPENARM_SIM_ROOT"])/"R05M-sources/R01/a0"
    assert hashlib.sha256((root/"views.json").read_bytes()).hexdigest()==(
        "b558e8543980686b375878c8df44de4ba07cf452bcdc0eed33ffb644dc474770")
    with TemporaryDirectory() as tmp:
        report=stage(Path(tmp))
        with chdir(root):
            import rua_r05.run
            import rua_r06.draft_trace
            import rua_r07b.spatial
            for module in (rua_r05.run,rua_r06.draft_trace,rua_r07b.spatial):
                p=Path(module.__file__)
                assert hashlib.sha256(p.read_bytes()).hexdigest()==report["overlay"][str(p.relative_to(tmp))]
            suite=unittest.defaultTestLoader.loadTestsFromNames(suites)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Joint))
        status=unittest.TextTestRunner(verbosity=2).run(suite)
        report.update(suites=suites,ran=status.testsRun,skipped=len(status.skipped),
                      passed=status.wasSuccessful(),writes_to_shared_tree=0)
        (OUT/"integration.json").write_text(json.dumps(report,indent=2))
        if not status.wasSuccessful() or status.skipped:
            raise SystemExit(1)


if __name__=="__main__":
    main()
