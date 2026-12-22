import json,unittest
from pathlib import Path
from rua_r05.workspace import Session

def choice(names):
    return dict(finish_reason='tool_calls',message=dict(tool_calls=[
        dict(type='function',id=str(i),function=dict(name=n,arguments='{}'))
        for i,n in enumerate(names)]))

class ReadBatches(unittest.TestCase):
    def test_historical_and_body_reads_coexist(self):
        s=object.__new__(Session)
        for names in [('hand_geometry','experience'),('read_asset','query_memory'),('read_review','experience')]:
            self.assertEqual([n for _,n,_ in s.parse_calls(choice(names),dict(snapshot_id='s'),spatial=True)],list(names))
    def test_motion_and_refresh_stay_rejected(self):
        s=object.__new__(Session)
        for name in ('move','gripper','observe','workspace','save_asset','remember_experience','sensor_history'):
            r=s.parse_calls(choice(['experience',name]),dict(snapshot_id='s'),spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
    @unittest.skipUnless(Path('runs/919fc9dc83cd4bb6a9a585d07eebf543/88.response').exists(),'S005 actual raw response unavailable')
    def test_real_S005_read_batch(self):
        s=object.__new__(Session)
        p=Path('runs/919fc9dc83cd4bb6a9a585d07eebf543')
        for n in (77,88,100,110,120,129):
            c=json.loads((p/f'{n}.response').read_bytes())['choices'][0]
            r=s.parse_calls(c,dict(snapshot_id='s'),spatial=True)
            self.assertNotIn('invalid_batch',[name for _,name,_ in r])

    def test_preview_cannot_mix_with_motion_or_refresh(self):
        s=object.__new__(Session)
        for name in ('move','gripper','observe','execute_plan','workspace','sensor_history','save_asset'):
            r=s.parse_calls(choice(['preview_move',name]),dict(snapshot_id='s'),spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
        r=s.parse_calls(choice(['preview_move','surface_point']),None,spatial=True)
        self.assertTrue(all(n=='invalid_batch' for _,n,_ in r))
