"""Offline planning orchestration only; no ROS or hardware."""
from unittest.mock import Mock
from task_runtime.moveit_port import MoveItPlanningPort


def port(tmp_path):
    p=object.__new__(MoveItPlanningPort);p.directory=tmp_path
    p._q=Mock(return_value=('msg',[0]*7,[0]*7));p._solve=Mock(return_value=[1]*7)
    p._valid=Mock(return_value={'valid':True,'contacts':[]})
    p._artifact=Mock(return_value={'plan':'new'})
    return p


def success():return {'status':'succeeded','plan':{'points':[{'positions':[0]*7},{'positions':[1]*7}]}}


def test_dense_collision_replans_and_preserves_failed_path(tmp_path):
    p=port(tmp_path);p._plan=Mock(side_effect=[success(),success()])
    p._check_path=Mock(side_effect=[{'status':'failed','error':'path_collision','evidence':{'contacts':[['finger','table']]}},{'status':'succeeded','checked':8}])
    r=p._prepare_pose({},[],'rev')
    assert r['status']=='succeeded' and p._plan.call_count==2
    assert len(list(tmp_path.glob('pose_attempt_*.json')))==2
    p._artifact.assert_called_once()


def test_moveit_invalid_path_replans(tmp_path):
    p=port(tmp_path);p._plan=Mock(side_effect=[{'status':'failed','error':'moveit_plan_failed','error_code':-2},success()]);p._check_path=Mock(return_value={'status':'succeeded'})
    assert p._prepare_pose({},[],'rev')['status']=='succeeded'
    assert p._plan.call_count==2


def test_retry_budget_and_no_bundle_on_failure(tmp_path):
    p=port(tmp_path);p._plan=Mock(return_value={'status':'failed','error':'moveit_plan_failed','error_code':-2})
    r=p._prepare_pose({},[],'rev')
    assert p._plan.call_count==5 and len(r['planning_attempts'])==5
    p._artifact.assert_not_called()


def test_endpoint_collision_does_not_retry(tmp_path):
    p=port(tmp_path);p._plan=Mock(return_value={'status':'failed','error':'moveit_plan_failed','error_code':-2});p._valid.return_value={'valid':False,'contacts':[['hand','table']]}
    assert p._prepare_pose({},[],'rev')['error']=='start_collision'
    assert p._plan.call_count==1


def test_geometry_convergence_does_not_bypass_executor_endpoint_accuracy(tmp_path):
    import numpy as np
    import pytest
    from scipy.spatial.transform import Rotation
    from unittest.mock import patch
    p=port(tmp_path);p.settings={'motion_seconds':8};p.model=Mock()
    endpoint=np.eye(4);endpoint[:3,:3]=Rotation.from_rotvec([.001204,0,0]).as_matrix();p.model.forward.return_value=endpoint
    with patch('task_runtime.moveit_port.bounded_reference',return_value=(None,{'endpoint_nominal_rad':[0]*7})):
        with pytest.raises(ValueError,match='goal_mismatch'):
            MoveItPlanningPort._solve(p,[0]*7,[0]*7,np.eye(4))


def test_marginal_endpoint_refined_or_rejected(tmp_path, monkeypatch):
    import json
    import numpy as np
    import pytest
    from types import SimpleNamespace
    from scipy.spatial.transform import Rotation
    from planning import compensation_aware_reference as solver

    def forward(q):
        t = np.eye(4)
        t[:3,:3] = Rotation.from_rotvec([q[0], 0, 0]).as_matrix()
        return t

    p = MoveItPlanningPort.__new__(MoveItPlanningPort)
    p.directory, p.settings = tmp_path, {'motion_seconds': 8}
    p.model = SimpleNamespace(forward=forward, within_limits=lambda q: True,
                              lower_bounds=-np.ones(7), upper_bounds=np.ones(7))
    q = np.zeros(7)
    q[0] = .00118446
    # Simulate the first solver exhausting its budget near the goal.
    original = solver.least_squares
    stalled = lambda fun, x, **kw: SimpleNamespace(x=x, nfev=kw['max_nfev'])
    monkeypatch.setattr(solver, 'least_squares', lambda fun, x, **kw:
                        (original if kw.get('method') == 'dogbox' else stalled)(fun, x, **kw))
    assert abs(p._solve(q, q, np.eye(4))[0]) <= .0011
    record = json.loads(next(tmp_path.glob('endpoint_*.json')).read_text())
    assert record['accepted'] and record['attempts'][0]['refinement']['used']
    monkeypatch.setattr(solver, 'least_squares', stalled)
    with pytest.raises(ValueError, match='moveit_and_pose6d_goal_mismatch'):
        p._solve(q, q, np.eye(4))
    p.search_deadline = 0.01
    with pytest.raises(TimeoutError, match='search_budget_exhausted'):
        p._solve(q, q, np.eye(4))
