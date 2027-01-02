import base64
from copy import deepcopy
import json
from unittest import TestCase
from .vision_window import VisionWindow,identify,link
from .upstream.kv_window import count_images_in_messages


def image(kind,key,camera):
    return 'data:image/png;base64,'+base64.b64encode((kind+key+camera).encode()).decode()


def series(n=8):
    ms=[dict(role='system',content='contract'),dict(role='user',content='goal')]
    receipts={}
    for i in range(n):
        sid='%032x'%i
        cid='child'+str(i)
        parent='parent'+str(i)
        r=dict(snapshot_id=sid)
        v=dict(status='program_returned',output={},components=[
            dict(id=cid,tool='get_robot_snapshot',result=deepcopy(r),images=2)])
        receipts[cid]=r
        receipts[parent]=v
        parts=[]
        for name in ('d415','d435'):
            parts.extend([dict(type='text',text=name),
                          dict(type='image_url',image_url=dict(url=image('snapshot',sid,name)))])
        ms.extend([dict(role='assistant',tool_calls=[dict(id=parent,function=dict(name='workspace'))]),
                   dict(role='tool',tool_call_id=parent,content=json.dumps(v)),
                   dict(role='user',content=parts)])
    return ms,receipts


class TestCameraEpoch(TestCase):
    def test_grouped_hysteresis_and_source_immutability(self):
        ms,refs=series()
        before=deepcopy((ms,refs))
        w=VisionWindow()
        self.assertEqual(w.apply(ms[:-3],refs,image)[0],ms[:-3])
        out,rec=w.apply(ms,refs,image)
        self.assertTrue(rec['triggered'])
        self.assertEqual((ms,refs),before)
        self.assertEqual(out[-6:],ms[-6:])
        self.assertEqual(rec['after'],4)
        self.assertTrue(all(g['new'] for g in rec['groups']))
        self.assertEqual(w.apply(ms,refs,None)[0],out)
        self.assertEqual(out[4]['content'],link((('snapshot','0'*32),)))
        ms[4]['content'][1]['image_url']['url']=image('different','key','d415')
        self.assertEqual(w.apply(ms,refs,None)[0][4],ms[4])

    def test_trigger_and_recall_failure(self):
        ms,refs=series(5)
        w=VisionWindow()
        w.prompt=w.manager.max_prompt_tokens
        self.assertEqual(w.apply(ms,refs,image)[0],ms)
        w.prompt+=1
        def read(kind,key,name):
            if key=='0'*32 and name=='d435':raise ValueError('unbound')
            return image(kind,key,name)
        out,rec=w.apply(ms,refs,read)
        self.assertTrue(rec['triggered'])
        self.assertEqual(ms[4],out[4])
        self.assertEqual(count_images_in_messages(out),6)

    def test_reject_mismatched_associations(self):
        for which in ('names','status','child','explicit','binding','payload'):
            m,r=series()
            if which=='names':m[4]['content'][0]['text']='d435'
            if which=='status':r['parent0']['execution_unknown']=True
            if which=='child':r['child0']['snapshot_id']='1'*32
            if which=='explicit':r['parent0']['components'][0]['tool']='review_snapshot'
            if which=='binding':m[2]['tool_calls'][0]['id']='stale'
            if which=='payload':m[3]['content']='{}'
            self.assertIsNone(identify(m,4,r))
            self.assertEqual(VisionWindow().apply(m,r,image)[0][4],m[4])

    def test_whole_dual_view_batch(self):
        ms,refs=series()
        # A two-snapshot batch crossing the low watermark stays whole.
        k=2+3*5
        parent=refs['parent5']
        parent['components'].extend(refs['parent6']['components'])
        ms[k+1]['content']=json.dumps(parent)
        ms[k+2]['content'].extend(ms[k+5]['content'])
        del ms[k+3:k+6]
        out,detail=VisionWindow().apply(ms,refs,image)
        self.assertTrue(detail['triggered'])
        self.assertEqual(out[-6:],ms[-6:])
        self.assertEqual(detail['after'],6)
