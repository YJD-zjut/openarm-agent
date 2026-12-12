"""Analyze historical basic-action bundles without importing the executor."""
import hashlib
import json
from pathlib import Path
import sys
from openarm_mcp.action_effect import analyze


def read_bundle(path):
    hashes = {}
    def load(name):
        raw = (path/name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    req = load('request.json')
    result = load('result.json')
    goal = load('goal.json') if (path/'goal.json').exists() else None
    report = analyze(path.name,req['request'],result,goal)
    report.update(snapshot_id=req['snapshot_reference']['snapshot_id'],sha256=hashes)
    return report


if __name__=='__main__':
    for path in sorted(Path(sys.argv[1]).glob('general_*')):
        if path.is_dir():
            try:
                row = read_bundle(path)
                print(json.dumps(row,allow_nan=False))
            except (KeyError,OSError,ValueError,TypeError) as error:
                print(json.dumps(dict(bundle_id=path.name,error=str(error))))
