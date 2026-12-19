"""Independent offline checks against 1f09d13, in Scientist simulation/.
Synthetic prismatic rig, injected point cloud, real static MuJoCo geometry. No step.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import numpy as np
import r03g_delegate as g
from r03f_loaded import deliver
if not __debug__:raise RuntimeError('enable assertions')

def rig(xml, arm_height=.22):
    bodies=['robot0_right_hand','robot0_arm']+['dummy%d'%i for i in range(7)]
    text='<mujoco><worldbody>'
    for i,name in enumerate(bodies):
        x,y,z=(0,0,.2) if i==0 else (.06,0,arm_height) if i==1 else (i,0,0)
        text+=f'<body name="{name}" pos="{x} {y} {z}"><joint type="slide" axis="1 0 0" limited="true" range="-.5 .5"/><geom type="box" size=".009 .009 .009"/>'
        if not i:text+='<site name="gripper0_grip_site" pos="0 0 -.05"/>'
        text+='</body>'
    xml.write_text(text+'</worldbody></mujoco>')

with TemporaryDirectory() as temp:
    xml=Path(temp)/'synthetic.xml'
    rig(xml)
    data=dict(arm_q=np.zeros(7),jaw=[0.,0.])
    lo,hi=g.bounds(dict(min_tcp_m=[-.01]*3,max_tcp_m=[.01]*3))
    def check(key,pt,expect,stop=.04,surface=0.,wide=False):
        path=[np.zeros(7),np.r_[stop,np.zeros(6)]]
        with patch.object(g,'visible_clouds',return_value={'sensor':np.array([pt])}):
            r=g.scan(xml,data,path,lo,hi+[.07 if wide else 0.,0.,0.],surface)
        print(key,r['clear'],r['excluded'],r['rows'][-1])
        assert r['clear']==expect
    check('clear',[.5,0,.2],True)
    check('table',[.5,0,.2],False,surface=.145)
    check('arm',[.06,0,.22],False)
    check('hand',[.04,0,.2],False)
    check('payload',[.04,0,.15],False)
    check('oversized_box_same_obstacle',[.04,0,.15],True,wide=True)
    check('unsampled_midpoint',[.02,0,.15],True)
    check('sampled_midpoint',[.02,0,.15],False,stop=.02)
    rig(xml,.2)
    check('self',[.5,0,.2],False,stop=.06)

state=dict(steps=81,status='confirmed',locked=False,
           contact_checks=dict(empty=False,opposed_recent=True,supported=False))
s=NS(current=lambda:state,actor=Mock(return_value=dict(status='partial')),unknown=False,event=Mock())
p=dict(epoch=1,call=['id','move',dict(frame='world')])
assert deliver(s,p,2)=='cancelled'
s.unknown=True
try:deliver(s,p,1)
except RuntimeError:pass
else:raise AssertionError('unknown')
s.unknown=False
for field in state['contact_checks']:
    flags=state['contact_checks']
    flags[field]=not flags[field]
    try:deliver(s,p,1)
    except RuntimeError:pass
    else:raise AssertionError(field)
    flags[field]=not flags[field]
s.actor.assert_not_called()
assert deliver(s,p,1)=='partial'
s.actor.assert_called_once()
print('epoch, unknown, contact gates, single partial handoff passed')
