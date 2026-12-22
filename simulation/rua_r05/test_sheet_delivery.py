import copy,unittest
from rua_r05.sheet_delivery import verify,SCOPE,FIELDS


class SheetSources(unittest.TestCase):
    def setUp(self):
        q=dict(snapshot_id='s',camera='wrist',x=12,y=34)
        value=dict(status='read',state_id='state',query=q,measured_sim_s=2.,world_m=[.1,.2,.3],valid_3x3=9,edge_or_missing=False,depth_span_m=.001,quality='local')
        self.events=[dict(kind='sample',snapshot_id='s',state=dict(id='state',time=2.)),dict(kind='metric',id='original_metric',result=value)]
        self.sheet=dict(snapshot_id='s',state_id='state',scope=SCOPE,columns=['recall_index','camera','x','y',*FIELDS],rows=[[7,'wrist',12,34,*[value[f]for f in FIELDS]]])
    def test_original_values_and_nonunique_sources(self):
        self.assertEqual(verify(self.sheet,self.events,2)[0]['matching_metric_events'],['original_metric'])
        self.events.append(dict(self.events[-1],id='same_value_second_call'))
        self.assertEqual(len(verify(self.sheet,self.events,3)[0]['matching_metric_events']),2)
    def test_altered_value_and_future_source_rejected(self):
        changed=copy.deepcopy(self.sheet);changed['rows'][0][5][0]+=.01
        with self.assertRaisesRegex(ValueError,'source or time'):verify(changed,self.events,2)
        with self.assertRaisesRegex(ValueError,'source or time'):verify(self.sheet,self.events,1)
    def test_new_capture_or_physical_execution_invalidates_binding(self):
        self.events.append(dict(kind='execution'))
        with self.assertRaisesRegex(ValueError,'physical execution'):verify(self.sheet,self.events,3)
        self.events[-1]=dict(kind='sample',snapshot_id='new',state=dict(id='state',time=2.))
        with self.assertRaisesRegex(ValueError,'current sampled'):verify(self.sheet,self.events,3)
