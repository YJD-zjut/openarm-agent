import importlib.util
from pathlib import Path


def module():
    p=Path(__file__).resolve().parents[1]/'execution_worker/candidate_search.py'
    s=importlib.util.spec_from_file_location('search_round2',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def test_diverse_families_before_peers_and_defer_only_matching_failure():
    m=module();c=[{'strategy':'oblique','approach_tilt_deg':30,'tool_roll_deg':0,'approach_azimuth_deg':a,'rotation_change_rad':i} for i,a in enumerate((0,90,180,270))]
    c.append({'strategy':'top_down','approach_tilt_deg':0,'rotation_change_rad':5})
    assert m.ordered_indices(c)[:2]==[0,4]
    h=[{'candidate':q,'result':{'error':'compensated_goal_not_reachable','failed_stage':'pregrasp_reference_solve'}} for q in c[:2]]
    assert m.defer_family(c[2],h)
    assert not m.defer_family(c[4],h)
    h[-1]['result']['error']='path_collision'
    assert not m.defer_family(c[2],h)


def test_arrival_policy_is_scoped(monkeypatch):
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'execution_worker'))
    import runner
    monkeypatch.delenv('OPENARM_APPROVED_POSITION_TOLERANCE_MM',raising=False)
    assert runner.arrival_position_tolerance_mm()==3
    monkeypatch.setenv('OPENARM_APPROVED_POSITION_TOLERANCE_MM','5')
    assert runner.arrival_position_tolerance_mm()==5


def test_arrival_recheck_preserves_original_and_never_commands(tmp_path,monkeypatch):
    import sys,json
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'execution_worker'))
    import runner
    monkeypatch.setattr(runner,'ROOT',tmp_path)
    retained=tmp_path/'generated/j4_terminal_test/last_cartesian_state.json'
    retained.parent.mkdir(parents=True);retained.write_text(json.dumps({'driver_pid':123}))
    base=tmp_path/'integrations/codex_openarm_mcp/runtime';base.mkdir(parents=True)
    bundle=base/'skills/test';out=bundle/'execution';out.mkdir(parents=True)
    original={'success':False,'error':'actual_goal_not_reached','stages':['pose6d','new_observation','arrival_check']}
    path=out/'result.json';path.write_text(json.dumps(original));before=path.read_bytes()
    (out/'arrival_policy.json').write_text(json.dumps({'position_tolerance_mm':3.,'orientation_tolerance_deg':1.}))
    class Hooks:
        arrived=False
        def observe(self):return {'revision':'new'}
        def assess(self,goal,observed):return {'arrived':self.arrived,'position_error_mm':2.9}
    h=Hooks()
    assert runner.reassess_completed_arrival(bundle,{'skill':'approach','driver_pid':123},original,h,None,3.) is None
    assert not (base/'observation_stage.json').exists()
    h.arrived=True
    result=runner.reassess_completed_arrival(bundle,{'skill':'approach','driver_pid':123},original,h,None,3.)
    assert result['assessment']['motion_commands']==0
    assert path.read_bytes()==before
    assert (base/'observation_stage.json').exists()
    original['error']='guard_fault'
    assert runner.reassess_completed_arrival(bundle,{'skill':'approach','driver_pid':123},original,h,None,3.) is None


def test_only_identical_path_and_geometry_are_duplicate():
    m=module()
    a={'key_tcp_poses':{'pregrasp':[[1,2,3]]},'_search_surface':{'normal':[0,0,1]}}
    assert m.duplicate_of(dict(a),[(7,a)])==7
    assert m.duplicate_of({**a,'key_tcp_poses':{'pregrasp':[[1,2,3.001]]}},[(7,a)]) is None
    assert m.duplicate_of({**a,'_search_surface':{'normal':[0,1,0]}},[(7,a)]) is None


def test_explicit_order_precedes_family_round_robin():
    m = module()
    rows = [dict(strategy='top_down', pose_estimate_kind=k, rotation_change_rad=i)
            for i, k in enumerate(('raw','support_constrained','raw','support_constrained'))]
    assert m.search_levels(rows) == ([0,1],[2,3])
    assert m.search_levels(rows,[3,1,2]) == ([3,1,2],[0])
