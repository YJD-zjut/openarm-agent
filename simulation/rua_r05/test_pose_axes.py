import unittest
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r05.pose_axes import axes,PoseAxes


class TestAxes(unittest.TestCase):
    def test_axes(self):
        for a in np.linspace(-np.pi,np.pi,17):
            target=dict(quat=Rotation.from_euler('ZX',[a,np.pi]).as_quat())
            result=axes(target)
            np.testing.assert_allclose(result['jaw_axis_world'],[np.sin(a),-np.cos(a),0],atol=1e-14)
            np.testing.assert_allclose(result['approach_world'],[0,0,-1],atol=1e-14)

    def test_no_motion_or_choice(self):
        class Parent:
            def predict_path(self,xml,p,q,goal):
                return dict(target=goal,end=None,joints=[q])
        class Subject(PoseAxes,Parent):pass
        goal=dict(quat=[0,0,0,1],xyz=[1,2,3])
        result=Subject().predict_path(None,None,7,goal)
        self.assertEqual(result.pop('goal_axes')['approach_world'],[0,0,1])
        self.assertEqual(result,dict(target=goal,end=None,joints=[7]))
