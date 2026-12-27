"""R07-B local checks. Test clocks below are constructed, not recorded tasks."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from .changes import Timeline
from .reader import CaptureWindows, Reader


class Tests(unittest.TestCase):
    def test_scope(self):
        book = CaptureWindows()
        a = ("A", "sub")
        first = dict(index=0, after_turn=None)
        later = dict(index=1, after_turn=3)
        book.record(a, 10, 20, first)
        book.record(a, 30, 40, later)

        def owner(lo, hi, scope=a):
            return book.owner(scope, dict(captured_ns=lo, published_ns=hi))

        self.assertEqual(owner(10, 19), first)
        self.assertEqual(owner(32, 35), later)
        self.assertIsNone(owner(3, 5))
        self.assertIsNone(owner(11, 20))
        self.assertIsNone(owner(11, 35))
        self.assertIsNone(owner(25, 26))
        self.assertIsNone(owner(32, 35, ("B","sub")))
        self.assertIsNone(owner(32, 35, ("A","another")))
        owner(11, 12)["index"] = 4
        self.assertEqual(owner(11, 12), first)

    def test_inner_gap_and_identity(self):
        # Synthetic metadata only. No image, arm or expert.
        timeline = Timeline(("run","watch"),"d435")
        def source(x, y):
            return dict(run="run", reference="watch", evidence="sample", sim_s=2.,
                        state=dict(state_id="measured"),
                        views=dict(d415=dict(revision=x), d435=dict(revision=y, evidence="e")),step=y)
        with self.assertRaises(ValueError):
            timeline.add(source(1,1),None)
        self.assertFalse(timeline.rows)
        from unittest.mock import patch
        obs = SimpleNamespace(identity=SimpleNamespace(camera="d435", time_s=2.),
                              body=dict(state_id="measured"))
        with patch("rua_r07bm.changes.contrast", return_value=({"mean_change":0},None,None)):
            timeline.add(source(2,4), obs)
            with self.assertRaises(ValueError):
                timeline.add(source(4,5), obs)
        self.assertEqual(timeline.summary()["missing_revision_ranges"], [(1,1),(3,3)])

    def test_scheduling(self):
        # Opt-in changes the speculation decision only.
        reader = object.__new__(Reader)
        reader.overlap = True
        reader.after_sample = True
        reader.selection = "change"

        def sample(i, score):
            return SimpleNamespace(camera_revision=i,overlap={"mean_change":score})
        peak = sample(7, 2.)
        reader.last = peak
        self.assertFalse(reader._speculate(peak))
        reader.last = sample(8, None)
        self.assertFalse(reader._speculate(peak))
        reader.last = sample(9, 1.)
        self.assertTrue(reader._speculate(peak))
        reader.last = sample(10, 3.)
        self.assertFalse(reader._speculate(reader.last))
        reader.after_sample = False
        self.assertTrue(reader._speculate(reader.last))
        reader.overlap = False
        self.assertFalse(reader._speculate(reader.last))

    def test_cross_task_and_revalidation(self):
        # Actual BL8 files. Artificial deletion and task windows in scratch only.
        orig = Path(os.environ["R04_OUTPUT"]).parent / "M05-R07BL8"
        src = Path("runs")/(orig/"run").read_text().strip()
        rows = [json.loads(s) for s in (src/"stream.jsonl").read_bytes().splitlines()]
        r1,r11,r35 = (rows[k-1] for k in (1,11,35))
        scope = src.name,r1["reference"]
        book = CaptureWindows()
        earlier = dict(index=0, after_turn=None)
        middle = dict(index=1, after_turn=6)
        later = dict(index=2, after_turn=11)
        book.record(scope,r1["captured_ns"],r11["published_ns"]+1,earlier)
        book.record(scope,r35["captured_ns"],r35["published_ns"]+1,middle)
        with TemporaryDirectory() as d:
            tmp = Path(d)/src.name
            (tmp/"stream").mkdir(parents=True)
            for row in (r1,r11,r35):
                shutil.copyfile(src/"stream"/row["file"],tmp/"stream"/row["file"])
            (tmp/"stream.jsonl").write_text("".join(json.dumps(r)+"\n" for r in (r1,r11,r35)))
            reader = Reader(tmp,scope[1],("d415",),"d415",middle,"change",None,None,False, windows=book)
            try:
                self.assertEqual(reader.read(36,later)["status"],"incomplete")
                a = reader.read(35,later,True)
                self.assertEqual((a["selected_revision"],a["latest_revision"]), (11,35))
                self.assertEqual(a["missing_revision_ranges"], [(2,10),(12,34)])
                self.assertEqual(a["initial_task"],earlier)
                self.assertEqual(a["producer_task"],earlier)
                self.assertEqual(a["latest_task"],middle)
                self.assertEqual(a["index_task"],middle)
                self.assertEqual(a["consumer_task"],later)
                self.assertIsNone(a["authorization"])
                self.assertEqual(reader.read(35,later)["evidence"],a["evidence"])
                # Only the copied file is invalidated. A cached choice cannot
                # silently validate altered evidence or trigger a new request.
                (tmp/"stream"/r11["file"]).write_bytes(b"altered")
                with self.assertRaises((OSError,ValueError,RuntimeError)):
                    reader.read(35,later)
                self.assertIn("error",reader.read(35,later))
            finally:
                reader.close()


if __name__ == "__main__":
    from .backlog import replay
    assert replay()["result"]["producer_task"] is None
    unittest.main(verbosity=2)
