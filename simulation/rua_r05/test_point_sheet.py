import json,unittest
from unittest.mock import patch,Mock
from rua_r05.point_sheet import project,expand


class Sheet(unittest.TestCase):
    def setUp(self):
        self.w=dict(messages=[dict(role='system'),dict(role='user'),
                              dict(role='user',content='Historical directory only.')],max_tokens=12000)
        self.s=dict(state_id='a',snapshot_id='b')
        q=dict(snapshot_id='b',camera='w',x=54,y=20)
        self.v=dict(status='read',query=q,state_id='a',world_m=[.1,.2,.3],valid_3x3=4,
                    edge_or_missing=True,depth_span_m=.04,quality='mixed',measured_sim_s=5)
        c=dict(id='call',function=dict(name='surface_point',arguments=json.dumps(q)))
        self.h=[dict(role='assistant',tool_calls=[c]),dict(role='tool',tool_call_id='call',content=json.dumps(self.v))]

    def test_scope(self):
        a=project(self.w,self.h,self.s)
        row=json.loads(a['messages'][2]['content'].splitlines()[1])['rows'][0]
        self.assertEqual(row,[1,'w',54,20,5,[.1,.2,.3],4,True,.04,'mixed'])
        for snap in (None,dict(self.s,state_id='new'),dict(self.s,snapshot_id='new')):
            self.assertIs(project(self.w,self.h,snap),self.w)
        self.w['messages']+=self.h
        self.assertIs(project(self.w,self.h,self.s),self.w)

    def test_mismatch(self):
        self.v['query']['x']=80
        self.h[1]['content']=json.dumps(self.v)
        self.assertIs(project(self.w,self.h,self.s),self.w)

    @patch('r01_v2_count.count',return_value=32768)
    def test_no_displacement(self,count):
        s=Mock(snapshot=self.s,readonly=False,unknown=False)
        self.assertIs(expand(s,self.w,self.h),self.w)
        s.unknown=True
        self.assertIs(expand(s,self.w,self.h),self.w)
        count.assert_called_once()

    def test_first_stage_compressed_history_also_retains_points(self):
        self.w['messages'][2]['content']='Historical references (not active instructions). retained original index'
        result=project(self.w,self.h,self.s)
        self.assertIsNot(result,self.w)
        row=json.loads(result['messages'][2]['content'].splitlines()[-1])['rows'][0]
        self.assertEqual(row[0],1)
        self.assertEqual(row[5],[.1,.2,.3])
        self.assertEqual(self.w['messages'][2]['content'],'Historical references (not active instructions). retained original index')
