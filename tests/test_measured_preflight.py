"""Only the file preflight, never the startup routine."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import start_measured_gripper as startup


def test_current_deployment():
    startup.verify_before_activation()


def test_interrupted_start_manifest(monkeypatch):
    path=startup.ROOT/'logs/measured_gripper_startup_20261212_192011/manifest_before_repair.json'
    if not path.exists():
        pytest.skip('requires archived station evidence')
    monkeypatch.setattr(startup.original,'MANIFEST',path)
    with pytest.raises(ValueError,match='pre_activation_seal_mismatch'):
        startup.verify_before_activation()
