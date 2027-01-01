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

    def test_binding_does_not_claim_identity(self):
        from .trace_view import referenced
        m=shared()
        row=dict(rgb=[80,40,7],span=[.1,.02],uv=[28,43],name='EVAL_ONLY')
        ref=dict(snapshot_id='s',surfaces=dict(d415=[row,dict(row,uv=[21,73])]),
                 clock=dict(sample_s=0),operation_number=1)
        q,n=referenced(m,{'a':ref})
        self.assertEqual(n['regions'][1]['center_px'],[21,73])
        self.assertEqual(n['regions'][0]['samples'],[[2,[17,50,170],[200,33,44]],None])
        self.assertNotIn('EVAL_ONLY',str(q))
        self.assertEqual(q[-1]['content'][:-1],m[-1]['content'])
        for bad in ({},{'a':ref,'b':ref},{'b':dict(ref,operation_number=0)},
                    {'a':dict(ref,clock={'sample_s':1.})},{'a':dict(ref,surfaces=dict(d415=[row]))},
                    {'a':dict(ref,partial=True)}):
            self.assertIs(referenced(m,bad)[0],m)

    def test_original_request_not_tool_or_stale(self):
        from .trace_view import quote_request, REMINDER
        q,_=project(shared())
        tasks=['first sentence\nsecond sentence.']
        a=tasks[0]
        fresh=[dict(role='system'),dict(role='user',content=a),*q]
        sent=deepcopy(fresh)
        copy=quote_request(fresh,tasks,a)
        self.assertEqual(fresh,sent)
        self.assertEqual(copy[:-1],fresh[:-1])
        self.assertEqual(copy[-1]['content'][:-1],fresh[-1]['content'])
        self.assertEqual(copy[-1]['content'][-1]['text'],REMINDER+a)
        for mixed in ([],[a,a],[a,'followup'],['tool string']):
            self.assertIs(quote_request(fresh,mixed,a),fresh)
        for bad in (copy,q,fresh[:-1],fresh[:1]+[dict(role='tool',content=a)]+fresh[2:]):
            self.assertIs(quote_request(bad,tasks,a),bad)

    def test_no_controller_or_task_difference(self):
        from .desktop import local_actor
        for scene in ('ordinary','latest-pulse','later-pulse'):
            for mode,old,new in [('samples','surface','cue'),('visual','watch','watch_cue')]:
                a,b=[local_actor(mode,h,'seeded',scene) for h in (old,new)]
                self.assertEqual(a.setup(),b.setup())
                self.assertEqual(a.writes,b.writes)
                self.assertEqual(a.system,b.system)
                self.assertEqual(a.watch_visual,b.watch_visual)
                for member in ['dispatch','move','arm_contact','preview','clearance']:
                    self.assertIs(getattr(a.sim_class,member),getattr(b.sim_class,member))
                self.assertEqual(a.initial_context,b.initial_context)
        with self.assertRaises(ValueError):
            local_actor('samples','watch_cue','seeded','ordinary')
