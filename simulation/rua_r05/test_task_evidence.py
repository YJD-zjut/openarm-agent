import unittest,json
from pathlib import Path
from rua_r05.task_evidence import window

class Scope(unittest.TestCase):
    def test_goal_boundary_excludes_old_correct_action(self):
        rows=[dict(time=0,event='old lift'),dict(time=1,event='boundary'),dict(time=2,event='new action')]
        self.assertEqual([x['event'] for x in window(rows,1,2)],['boundary','new action'])
    def test_missing_boundary_is_unknown_not_whole_trajectory(self):
        for start,end in ((.5,2),(0,3),(2,1),(float('nan'),2)):
            with self.assertRaises(ValueError):window([dict(time=0),dict(time=1),dict(time=2)],start,end)
    @unittest.skipUnless(Path('runs/337b2a0503a149d8bbcad4a4103a078a').exists(),'S004 raw archive unavailable')
    def test_actual_sequential_task_negative_label_confound(self):
        from r01_a11_score import assess
        p=Path('runs/337b2a0503a149d8bbcad4a4103a078a')
        rows=list(map(json.loads,(p/'evaluation/a11.jsonl').read_text().splitlines()))
        ledger=next(z for f in p.glob('*.jsonl')
                    if (z:=list(map(json.loads,f.read_text().splitlines()))) and z[0].get('kind')=='start')
        follow=next(r for r in ledger if r['kind']=='research_followup')
        bodies=[r['result'].get('body') for r in ledger if r['kind']=='receipt' and r.get('wall_ns',0)<follow['wall_ns']]
        measured=next(b for b in reversed(bodies) if isinstance(b,dict) and b.get('id')==follow['state_id'])
        scoped=window(rows,measured['time'],rows[-1]['time'])
        self.assertEqual(assess(rows,'21')['reason'],'non_target_lift')
        self.assertEqual(assess(scoped,'21')['reason'],'supported')
