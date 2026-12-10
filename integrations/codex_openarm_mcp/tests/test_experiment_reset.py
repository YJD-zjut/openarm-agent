"""Operator reset preconditions; no robot or scene service."""
import importlib.util
from pathlib import Path
from unittest.mock import Mock
import pytest


def script():
    root=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('experiment_reset',root/'scripts/reset_experiment_to_observation.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


@pytest.mark.parametrize('marker',['attempts/active.json','interrupted_motion.json'])
def test_retained_unknown_or_active_records_are_never_deleted(tmp_path,marker):
    p=tmp_path/marker;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('{}')
    with pytest.raises(RuntimeError):script().checked_previous_operations(tmp_path)
    assert p.read_text()=='{}'


def test_closed_stage_can_be_reset_only_by_explicit_operator_route(tmp_path,monkeypatch):
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{'phase':'closed','receipt':{'skill':'grasp'}})
    assert script().checked_previous_operations(tmp_path)['phase']=='closed'
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self:{'phase':'unknown'})
    with pytest.raises(RuntimeError):script().checked_previous_operations(tmp_path)


def test_missing_operator_confirmation_does_not_read_or_move(monkeypatch):
    module=script();check=Mock();monkeypatch.setattr(module,'checked_previous_operations',check)
    monkeypatch.setattr('sys.argv',['reset','--execute'])
    with pytest.raises(SystemExit):module.main()
    check.assert_not_called()
