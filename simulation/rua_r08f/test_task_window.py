from copy import deepcopy
import json
from unittest import TestCase
from .task_window import project,boundary
from .test_vision_window import series


def example():
    hist,refs=series(3)
    issued={}
    for m in hist:
        for call in m.get('tool_calls') or []:
            call['function']['arguments']='{"code":"sample()"}'
            issued[call['id']]=dict(tool='workspace',arguments=dict(code='sample()'))
    hist[8:8]=[dict(role='assistant',content='answer'),dict(role='user',content='followup')]
    return hist,deepcopy(hist),refs,issued


class TestPriorTask(TestCase):
    def test_projection(self):
        hist,msg,ref,issued=example()
        before=deepcopy((hist,msg,ref,issued))
        out,keys=project(hist,msg,ref,issued)
        self.assertEqual(keys,['parent0','parent1'])
        self.assertEqual([i for i,m in enumerate(msg) if m!=out[i]],[3,6])
        self.assertEqual(before,(hist,msg,ref,issued))
        self.assertEqual(json.loads(out[3]['content'])['full_receipt'],'parent0')
        self.assertEqual(project(hist[:10],msg[:10],ref,issued)[1],['parent0'])

    def test_raw_instructions(self):
        hist,msg,ref,issued=example()
        hist[9]['content']=hist[4]['content']
        self.assertFalse(boundary(hist))
        self.assertEqual(project(hist,msg,ref,issued),(msg,[]))
        hist,msg,ref,issued=example()
        hist[8]['tool_calls']=[dict(id='extra')]
        self.assertFalse(boundary(hist))

    def test_unbound(self):
        for change in range(6):
            hist,msg,ref,issued=example()
            if change==0:ref['child0']['snapshot_id']='different'
            if change==1:issued['parent0']['arguments']['code']='bad()'
            if change==2:del ref['child0']
            if change==3:msg[3]['tool_call_id']='parent1'
            if change==4:hist[2]['tool_calls'][0]['function']['arguments']='?'
            if change==5:msg[9]['content']='other instruction'
            self.assertEqual(project(hist,msg,ref,issued),(msg,[]))
        hist,msg,ref,issued=example()
        msg[3]['content']='{"fake":true}'
        self.assertNotIn('parent0',project(hist,msg,ref,issued)[1])

    def test_pin_explicit_abnormal_and_latest_measurement(self):
        for change in ('partial','halted','execution_unknown','execution_guard_state',
                       'error','review_snapshot','full_receipt','motion','interrupted'):
            hist,msg,ref,issued=example()
            p=ref['parent0']
            v=ref['child0']
            if change=='motion':
                v.update(attempt_id='a',motion_readback={'measured':True})
            elif change=='execution_guard_state':
                v[change]=dict(locked=True)
            elif change in ('review_snapshot','full_receipt'):
                p['components'][0]['tool']=change
            elif change=='interrupted':
                p['status']=change
            else:
                v[change]=True
            p['components'][0]['result']=deepcopy(v)
            hist[3]['content']=msg[3]['content']=json.dumps(p)
            self.assertEqual(project(hist,msg,ref,issued)[1],['parent1'])
