import tempfile,unittest
from pathlib import Path
from rua_r05.assets import Assets
from rua_r05.asset_access import read


class Stores(unittest.TestCase):
    def test_alias_and_collision_preserve_both(self):
        with tempfile.TemporaryDirectory() as d:
            a=Assets(Path(d)/'journal')
            saved={'cube_map':[{'px':[184,248],'z':.0287}]}
            r=read(a,saved,'cube_map')
            self.assertEqual(r['workspace']['value'],saved['cube_map'])
            self.assertFalse(r['same_key_in_both_stores'])
            r['workspace']['value'].clear()
            self.assertTrue(saved['cube_map'])
            a.put('cube_map',{'other':1},{'verification':'unverified'})
            r=read(a,saved,'cube_map')
            self.assertTrue(r['same_key_in_both_stores'])
            self.assertEqual(r['current']['value'],{'other':1})
            self.assertEqual(r['workspace']['value'],saved['cube_map'])
            self.assertEqual(read(a,saved)['workspace_keys'],['cube_map'])
            self.assertFalse(read(a,{})['workspace_keys'])
            with self.assertRaises(ValueError):read(a,saved,'missing')

    def test_writer_identity_and_failed_replacement(self):
        from rua_r05.asset_access import remember_write,with_source
        writers={}
        saved={'x':[0]}
        def write(cid,output):
            remember_write(writers,saved,'x',cid,dict(snapshot_id='old'),
                    dict(body=dict(id='end',steps=5,time=.25),output=output,status='read'))
        with tempfile.TemporaryDirectory() as d:
            store=Assets(Path(d)/'journal')
            def lookup():return with_source(read(store,saved,'x'),writers,saved)['workspace']
            write('first',dict(result=saved['x']))
            write('failed',dict(error='failed write'))
            self.assertEqual(lookup()['writer']['call_id'],'first')
            saved['x']=[0]
            self.assertNotIn('writer',lookup())
            write('second',dict(result=saved['x']))
            item=lookup()
            self.assertEqual(item['writer']['call_id'],'second')
            item['writer']['entry_view'].clear()
            self.assertEqual(lookup()['writer']['entry_view']['snapshot_id'],'old')
            self.assertEqual(lookup()['verification'],'unverified')

    def test_actual_workspace_actor_and_read(self):
        from r03g2_test import fake
        from rua_r05.workspace import Session
        from types import SimpleNamespace
        s=fake()
        s.__class__=Session
        s.asset_sources=True
        s.unknown=False
        s.deadline=float('inf')
        s.current=lambda:dict(id='state1',time=1.25,steps=25,locked=False)
        s.snapshot=dict(snapshot_id='snap',state_id='state1')
        with tempfile.TemporaryDirectory() as folder:
            s.arm=SimpleNamespace(run=Path(folder))
            result=s.actor('original','workspace',dict(key='x',code='result = [3, 4]'))
            self.assertEqual(result['output']['result'],[3,4])
            s.snapshot=dict(snapshot_id='later',state_id='state2')
            x=s.actor('later','read_asset',dict(key='x'))['asset']['workspace']
            self.assertEqual(x['writer']['entry_view']['snapshot_id'],'snap')
            self.assertEqual(x['writer']['return_steps'],25)
            self.assertEqual(x['value'],[3,4])
