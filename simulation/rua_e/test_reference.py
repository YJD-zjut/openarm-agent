import unittest
from jsonschema import validate,ValidationError
from rua_e.reference import References,schema
from rua_e.episode import Trial


class RegionBinding(unittest.TestCase):
    def setUp(self):
        self.refs=References()
        self.views={'d415':[dict(top=[x,0,0],rgb=[0,0,0]) for x in (0,1)]}
        s=dict(snapshot_id='a',camera='d415')
        e=dict(source=s,region_id='r',correspondence=[
               dict(index=j,centre_in_mask=True,centre_depth_to_top_m=.001) for j in range(2)])
        self.report=dict(source=s,results=[dict(backend=dict(description='query'),
            regions=[dict(region_id='r',display_label='R1',evidence=e)])])
        self.options=self.refs.offer(self.report,self.views['d415'])['patches']

    def test_all_and_legacy(self):
        self.assertEqual(len(self.options),2)
        api=Trial('E03','hold').setup()[1]
        params=schema(api[3])['function']['parameters']
        for j,r in enumerate(self.options):
            a=dict(patch_ref=r['patch_ref'])
            validate(a,params)
            old=dict(snapshot_id='a',view='d415',index=j)
            validate(old,params)
            self.assertEqual(self.refs.resolve(a,'a',self.views),old)
            self.assertEqual(self.refs.resolve(old,'a',self.views),old)
        with self.assertRaises(ValidationError):validate(dict(index=0),params)

    def test_stale_or_changed(self):
        a=dict(patch_ref=self.options[0]['patch_ref'])
        for data in (dict(a,index=1),dict(a,view='d'),dict(a,snapshot_id='b'),dict(patch_ref='unknown')):
            with self.assertRaises(ValueError):self.refs.resolve(data,'a',self.views)
        with self.assertRaises(ValueError):self.refs.resolve(a,'later',self.views)
        self.views['d415'].reverse()
        with self.assertRaises(ValueError):self.refs.resolve(a,'a',self.views)

    def test_no_depth_or_overlap(self):
        links=self.report['results'][0]['regions'][0]['evidence']['correspondence']
        links[0]['centre_in_mask']=False
        links[1]['centre_depth_to_top_m']=None
        self.assertFalse(self.refs.offer(self.report,self.views['d415'])['patches'])
