from copy import deepcopy
from unittest import TestCase
import math
import cv2
import numpy as np
from .clearance_view import compact,distance_mm,polygon,project,view,axes,half,table
from .cell_view import display
from .task_window_probe import session


def rectangle(a=.42):
    return dict(top=(table+axes@np.array([.02,-.03,half[2]+.115])).tolist(),
                height=.115,span=[.08,.04],yaw=a)


def examples():
    snap=dict(snapshot_id='s',operation_number=3,surfaces=dict(d415=[rectangle()],d435=[]))
    band=dict(margin_mm=15.7,outside_including_solver_tolerance=False,tolerance_bound_mm=.2)
    geometry=dict(carry=band,lower=band,scope='wrist bound only',shoulder_base_xy_m=[0.,-.15])
    rows=[]
    for x in [.3,.4,.35,.25]:
        checks=[dict(yaw_delta_deg=a,result='transport_ik') for a in [0,10,-10,20,-20,30,-30,45,-45]]
        ok=x==.4
        checks[-1]=dict(yaw_delta_deg=-45,result='nominal_clear') if ok else dict(
            yaw_delta_deg=-45,result='lower_blocked',first_predicted_pair=['u','v',-.002])
        rows.append(dict(request=dict(frame='base_xy',x_m=x,y_m=0.),base_xy_m=[x,0.],
                         table_center_margins_m=[.1,.13],relative_geometry=geometry,
                         nominal_clear=ok,checks=checks))
    result=dict(snapshot_id='s',operation_number=3,sim_s=1.,rows=rows,executed=False,
                dispatch_authorization=None,scope='prediction',
                body_only_samples=dict(base_xy_m_and_nearest_edge_mm=[[.3,0.,100]]))
    return snap,result


def batch():
    snap,v=examples()
    hist=[]
    msg=[]
    for pid,name,result in [('a','get_robot_snapshot',snap),('b','placement_probes',v)]:
        c=dict(id=pid+'1',tool=name,result=result,images=2 if pid=='a' else 0)
        r=dict(status='program_returned',components=[c],output=dict(result=result),
               halted=False,execution_unknown=False)
        a=dict(role='assistant',tool_calls=[dict(id=pid,function=dict(name='workspace',arguments='{}'))])
        m=dict(role='tool',tool_call_id=pid,content=compact(r))
        hist.extend([a,m])
        msg.extend([a,dict(m,content=compact(display(pid,r,mode='receipts')))])
    return hist,msg,session(hist)


class TestClearance(TestCase):
    def test_rotated_and_raised(self):
        for angle in (0.,.47,-.7):
            c,s=math.cos(angle),math.sin(angle)
            p=polygon(rectangle(angle))
            for dx,dy,expected in [(0.,0.,-20.),(.04,0.,0.),(.043,.024,5.),(0.,-.03,10.)]:
                uv=[.02+c*dx-s*dy,-.03+s*dx+c*dy,half[2]]
                xy=(table+axes@np.array(uv))[:2]
                self.assertEqual(distance_mm(xy,[p]),[expected])
        # OpenCV upstream test_contours.cpp regression_10222 (large integer polygon).
        boundary=np.int32([[0,0],[0,100000],[100000,100000],[100000,50000],[100000,0]])
        self.assertGreater(cv2.pointPolygonTest(boundary,(40000.,40000.),False),0)

    def test_missing_visibility_and_stale(self):
        snap,v=examples()
        snap['surfaces']['d415'].clear()
        p=view(v,snap,'b1')
        self.assertEqual(p['visible_source']['visible'],'unknown')
        self.assertIsNone(p['rows'][0]['visible_mm'])
        self.assertNotIn('visible_mm_in_sample_order',p['body_only_samples'])
        for k in [dict(snapshot_id='other'),dict(operation_number=True),dict(executed=True),
                  dict(dispatch_authorization=True),dict(operation_number=3.)]:
            with self.assertRaises(ValueError):view(dict(v,**k),snap,'b1')

    def test_no_reorder_or_in_place_edits(self):
        import json
        hist,msg,s=batch()
        before=deepcopy((hist,msg,s))
        out,ids=project(hist,msg,s.receipts,s.issued)
        self.assertEqual(ids,['b'])
        self.assertEqual((hist,msg,s),before)
        r=json.loads(out[-1]['content'])['components'][0]['result']
        for a,b in zip(s.receipts['b1']['rows'],r['rows'],strict=True):
            self.assertEqual(a['base_xy_m'],b['base_xy_m'])
            self.assertIs(a['nominal_clear'],b['nominal_clear'])
            self.assertEqual(a['checks'],[dict(r['checks'][i],yaw_delta_deg=y)
                                        for y,i in b['yaw_deg_check_index0']])
        self.assertEqual(out[:-1],msg[:-1])
        self.assertEqual(project(hist,out,s.receipts,s.issued),(out,[]))

    def test_inconsistent_source_or_presentation(self):
        hist,msg,s=batch()
        for which in range(6):
            h,m,t=deepcopy((hist,msg,s))
            if which==0:m[-1]['content']=m[-1]['content'].replace('lower_blocked','nominal_clear')
            if which==1:t.receipts['a1']['operation_number']=2
            if which==2:t.issued['b']['arguments']={'code':'other'}
            if which==3:h[-1]['content']='{}'
            if which==4:t.receipts['b']['execution_unknown']=True
            if which==5:m[-1]['tool_call_id']='a'
            self.assertEqual(project(h,m,t.receipts,t.issued),(m,[]))

    def test_probe_row_errors_preserve_other_bound_history(self):
        hist,msg,s=batch()
        _,base=examples()
        for extra in ([],base['rows'][:1]):
            q=dict(base,rows=extra+[dict(request=dict(x_m=.3,y_m=.1,frame='base_xy'),
                                         base_xy_m=[.3,.1],error='placement_precondition')])
            a=dict(role='assistant',tool_calls=[dict(id='c',function=dict(name='workspace',arguments='{}'))])
            child=dict(id='c1',tool='placement_probes',result=q,images=0)
            receipt=dict(status='program_returned',components=[child],output=dict(result=q),
                         execution_unknown=False,halted=False)
            m=dict(role='tool',tool_call_id='c',content=compact(receipt))
            h=hist+[a,m]
            w=msg+[a,m]
            s=session(h)
            self.assertEqual(project(h,w,s.receipts,s.issued),(w,[]))
            out,keys=project(h,w,s.receipts,s.issued,row_errors=True)
            self.assertEqual(keys,['b'])
            self.assertEqual(out[-1],m)
            self.assertIs(view(q,examples()[0],'c1',row_errors=True),q)
            for bad in (dict(snapshot_id='changed'),dict(executed=True),dict(operation_number=False)):
                with self.assertRaises(ValueError):view(dict(q,**bad),examples()[0],'c1',row_errors=True)
            s.receipts['c1']=dict(q,rows=[])
            self.assertEqual(project(h,w,s.receipts,s.issued,row_errors=True),(w,[]))

    def test_profile_scope(self):
        from .desktop import local_actor
        def build(geometry,history='current_window'):
            return local_actor('samples',history,geometry,'framed_pair',workspace='coder')
        base=build('departure')
        alt=build('clearance')
        self.assertFalse(base.clearance_view)
        self.assertTrue(alt.clearance_view)
        self.assertEqual(base.setup(),alt.setup())
        self.assertEqual(base.system,alt.system)
        with self.assertRaises(ValueError):build('clearance','compact')
