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

    def test_one_refresh_with_snapshot_independent_assets(self):
        s=object.__new__(Session)
        for order in (['observe','read_asset'],['read_asset','read_asset','observe'],
                      ['hand_geometry','read_asset','observe','read_body_state']):
            c=choice(order)
            c['message']['tool_calls'][order.index('read_asset')]['function']['arguments']='{"key":"a"}'
            parsed=s.parse_calls(c,None,spatial=True)
            self.assertEqual([n for _,n,_ in parsed],order)
            self.assertEqual(parsed[order.index('read_asset')][2],dict(key='a'))
        def rejected(c,spatial=True):
            parsed=s.parse_calls(c,dict(snapshot_id='s'),spatial=spatial)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in parsed))
        for n in ('move','observe','workspace','surface_point','save_asset','preview_move','execute_plan','gripper'):
            rejected(choice(['read_asset','observe',n]))
        for i,args in ((0,'{"key":1}'),(0,'{"snapshot_id":"s"}'),(1,'{"key":"a"}')):
            c=choice(['read_asset','observe'])
            c['message']['tool_calls'][i]['function']['arguments']=args
            rejected(c)
        c=choice(['read_asset','observe'])
        rejected(c,False)
        for flag in ('readonly','unknown','diagnostic'):
            setattr(s,flag,True)
            rejected(c)
            setattr(s,flag,False)
