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
