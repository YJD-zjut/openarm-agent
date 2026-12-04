import ast
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'scripts/run_official_zero_measurement.py'


def test_preview_does_not_import_sdk_or_open_socket():
    result = subprocess.run([sys.executable, str(ENTRY)], capture_output=True, text=True, timeout=5)
    assert result.returncode == 0
    assert json.loads(result.stdout)['zero_write_possible'] is False


def test_noninteractive_execution_refused_before_sdk_import():
    result = subprocess.run([sys.executable, str(ENTRY), '--execute', '--supported',
                             '--clear-workspace', '--brake-ready'],
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 2 and 'Interactive terminal' in result.stderr


def test_no_zero_write_api_in_entry():
    tree = ast.parse(ENTRY.read_text())
    assert not any(isinstance(n, ast.Attribute) and
                   n.attr in ('set_zero_all', 'set_zero_position', 'write_zero') for n in ast.walk(tree))
