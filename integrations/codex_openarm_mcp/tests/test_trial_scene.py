import importlib.util,json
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
    else:
        with pytest.raises(ValueError,match='current_or_unknown_owner'):m.reconcile_previous_target(manager,{'id':'cube'},**kwargs)
        manager.release_candidate.assert_not_called()
