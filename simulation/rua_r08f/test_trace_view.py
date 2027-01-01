import unittest,json
from copy import deepcopy
from .trace_view import project, PREFIX


def shared():
    m=[dict(role=r) for r in ('tool','user','assistant','tool','user')]
    row=[4,5,2,[17,50,170],[200,33,44]]
    blank=[0,4]
    v=dict(status='completed',attempt_id='t',observation_before='s',operation_number=2,
        motion_readback=dict(end_s=2),sequence=dict(anchor_snapshot='s',camera='d415',
        samples=[[1,'i',[row,blank]]]),feedback_end=dict(attempt_id='t',sim_s=2,evidence_id='j',
        reprojected=dict(snapshot='s',at_s=0,patches=[blank,row])))
    m[0]['content']=json.dumps(v)
    m[1]['content']=[]
    m[2]['tool_calls']=[dict(id='c',function=dict(name='get_robot_snapshot'))]
    m[3].update(tool_call_id='c',content=json.dumps(dict(operation_number=2,
        snapshot_id='new',clock=dict(previous_query=['s',0],sample_s=2))))
    m[4]['content']=[dict(type='text',text=c) if c else dict(type='image_url')
                     for c in ('d415',None,'d435',None)]
    return m


class TraceView(unittest.TestCase):
    def test_bind_and_transpose(self):
        m=shared()
        before=deepcopy(m)
        q,r=project(m)
        self.assertEqual(before,m)
        self.assertEqual(m[:-1],q[:-1])
        self.assertEqual(q[-1]['content'][:-1],m[-1]['content'])
        self.assertEqual(json.loads(q[-1]['content'][-1]['text'][len(PREFIX):]),r)
        self.assertEqual(r['by_source_patch'][0],[[2,[17,50,170],[200,33,44]],None])
        self.assertEqual(r['by_source_patch'][1][0],None)
        self.assertEqual(project(q),(q,None))

    def test_mismatches(self):
        for i,k,v in [(0,'status','unknown'),(0,'partial',True),(0,'halted',True),
                      (0,'attempt_id','u'),(0,'operation_number',3),(0,'sequence',None),
                      (3,'clock',dict(previous_query=['s',0],sample_s=3)),
                      (3,'snapshot_id','s'),(0,'observation_before','other')]:
            m=shared()
            m[i]['content']=json.dumps(dict(json.loads(m[i]['content']),**{k:v}))
            self.assertIs(project(m)[0],m)
        m=shared()
        m[-2]['tool_call_id']='different'
        self.assertIs(project(m)[0],m)

    def test_no_motion_scope(self):
        for m in [[],shared()[1:],shared()+[dict(role='user',content='another goal')]]:
            self.assertIs(project(m)[0],m)
