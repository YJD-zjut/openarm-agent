import copy,importlib.util,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


def module():
    p=Path(__file__).resolve().parents[1]/'execution_worker/trial_scene.py'
    spec=importlib.util.spec_from_file_location('trial_scene_test',p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_unattached_scene_is_unchanged():
    m=module();manager=SimpleNamespace(backend=Mock(),_objects=lambda scene:({},{}))
    assert not m.reconcile_previous_target(manager,{'id':'cube'},revision='new',current={},stage={},preparation_root=None,bundle_root=None)


@pytest.mark.parametrize('old_pid,allowed',[(1,True),(2,False)])
def test_only_previous_driver_attachment_is_reconciled(tmp_path,old_pid,allowed,monkeypatch):
    m=module();monkeypatch.setattr(m,'attachment_geometry',lambda a:a)
    attachment={'object':{'id':'cube'}}
    prep=tmp_path/'preparation/continuation_old';prep.mkdir(parents=True)
    bundles=tmp_path/'skills/continuation_old';bundles.mkdir(parents=True)
    (prep/'scene_state.json').write_text(json.dumps({'cube':{'state':'ATTACHED','attachment':attachment}}))
    (bundles/'bundle.json').write_text(json.dumps({'driver_pid':old_pid}))
    manager=SimpleNamespace(backend=Mock(),_objects=lambda scene:({}, {'cube':attachment}),records={},
        release_candidate=Mock(),confirm_release=Mock(),path=tmp_path/'state.json')
    kwargs=dict(revision='new',current={'driver_pid':2},stage={'phase':'local','receipt':{'skill':'move_to_observation_pose'}},preparation_root=prep.parent,bundle_root=bundles.parent)
    if allowed:
        assert m.reconcile_previous_target(manager,{'id':'cube'},**kwargs)
        manager.confirm_release.assert_called_once()
        assert manager.confirm_release.call_args.kwargs['evidence_revision']=='new'
    else:
        with pytest.raises(ValueError,match='current_or_unknown_owner'):m.reconcile_previous_target(manager,{'id':'cube'},**kwargs)
        manager.release_candidate.assert_not_called()


def test_failed_lift_owner_lookup_preserves_current_release_revision(tmp_path,monkeypatch):
    """A rejected Lift has an attachment record but no execution bundle."""
    from openarm_mcp import task_evidence
    m=module();monkeypatch.setattr(m,'attachment_geometry',lambda a:a)
    attachment={'link_name':'tcp','object':{'id':'cube'}}
    prep=tmp_path/'preparation/continuation_failed';prep.mkdir(parents=True)
    bundles=tmp_path/'skills';bundles.mkdir()
    evidence=tmp_path/'evidence'/'snapshot';evidence.mkdir(parents=True)
    snapshot={'frames':{'d435':{'revision':'old-grasp'}},'decision_evidence':{'reference':{
        'source':'recorded_current_task_observation','replay':False,'driver_pid':1}}}
    (evidence/'snapshot.json').write_text(json.dumps(snapshot))
    (evidence/'manifest.json').write_text('{}')
    monkeypatch.setattr(task_evidence,'load',lambda reference:(snapshot,evidence))
    (prep/'scene_state.json').write_text(json.dumps({'cube':{
        'state':'ATTACHED','attachment':attachment,'grasp_evidence_revision':'old-grasp'}}))
    # Scanning an unrelated record with no grasp revision must not erase the
    # current observation revision or turn a valid release into a rejection.
    unrelated=prep.parent/'continuation_unrelated';unrelated.mkdir()
    (unrelated/'scene_state.json').write_text('{}')
    from scene.manager import SceneManager
    scene={'world':{'collision_objects':[]},'robot_state':{'attached_collision_objects':[attachment]}}
    def apply(diff):
        scene['world']['collision_objects']=copy.deepcopy(diff['world']['collision_objects'])
        scene['robot_state']['attached_collision_objects']=[]
        return True
    backend=SimpleNamespace(read=lambda:copy.deepcopy(scene),apply=Mock(side_effect=apply))
    manager=SceneManager(backend,tmp_path/'state.json',{})
    manager.confirm_release=Mock(wraps=manager.confirm_release)
    assert m.reconcile_previous_target(manager,{'id':'cube'},revision='current-observation',
        current={'driver_pid':2},stage={'phase':'local','receipt':{'skill':'move_to_observation_pose'}},
        preparation_root=prep.parent,bundle_root=bundles)
    manager.confirm_release.assert_called_once_with('cube',{'id':'cube'},
        evidence_revision='current-observation',released=True,in_region=True)
    audit=json.loads((tmp_path/'previous_trial_attachment_reconciliation.json').read_text())
    assert audit['revision']=='current-observation'
    assert audit['previous_driver_pid']==1
    assert manager.records['cube']['state']=='WORLD'
    assert manager.records['cube']['revision']=='current-observation'
    assert scene['robot_state']['attached_collision_objects']==[]
    assert [obj['id'] for obj in scene['world']['collision_objects']]==['cube']
    backend.apply.assert_called_once()
