from unittest import TestCase
from .reach import explain
from .desktop import local_actor


class TestReach(TestCase):
    def test_same_body(self):
        a=local_actor(history='archive')
        b=local_actor(history='archive',geometry='bound')
        self.assertEqual(a.setup(),b.setup())
        self.assertEqual(a.writes,b.writes)
        self.assertIs(a.sim_class,b.sim_class)
        self.assertEqual(a.system,b.system)

    def test_necessary_only(self):
        g=dict(frame='base',units='m',current_tcp=[.2,0,.3],shoulder_axis_point=[0.,-.1,.5],
               requested_xy=[.33,.14],wrist_axis_point_in_tcp=[0,0,-.16],
               high_low_min_wrist_distance=[.43,.445],shoulder_to_wrist_upper_bound=.436)
        v=explain(g)
        self.assertEqual(v['lower']['margin_mm'],-9)
        self.assertTrue(v['lower']['outside_including_solver_tolerance'])
        self.assertFalse(v['carry']['outside_including_solver_tolerance'])
        self.assertFalse(explain(dict(g,high_low_min_wrist_distance=[.4361,.438]))
                         ['carry']['outside_including_solver_tolerance'])
        for invalid in [None,{},dict(g,units='mm'),dict(g,wrist_axis_point_in_tcp=[0,float('nan'),0])]:
            self.assertIsNone(explain(invalid))

    def test_no_solution_does_not_imply_bound_failure(self):
        self.assertIsNone(explain(dict(reason='bounded_transport_search_failed')))


def recorded(paths):
    import json
    data=[]
    for p in paths:
        e=json.loads((p/'events.json').read_bytes())
        for op in e['calls']:
            result=op['result']
            if op['tool']!='place_on_support' or result.get('reason')!='bounded_transport_search_failed':
                continue
            g=result['placement_geometry']
            v=explain(g)
            data.append(dict(run=p.name,turn=op['i'],xy=g['requested_xy'],feedback=v,
                             old_search=result['transport_search']['first_failed_check_counts']))
    return data


if __name__=='__main__':
    from pathlib import Path
    import sys,json
    print(json.dumps(recorded(list(map(Path,sys.argv[1:]))),indent=1))
