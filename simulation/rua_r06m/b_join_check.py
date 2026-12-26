"""Apply the original two physical checks to BJOIN3 with only a new input root."""
from pathlib import Path
import os
import runpy
import json

out = Path(os.environ['R04_OUTPUT'])
job = out.parent/'M05-R06BJOIN3'
assert (job/'exit').read_text().split()[-1] == '0'
os.chdir(job/'stage/simulation')
run = Path('runs')/(job/'run').read_text()
w = json.loads((run/'window.json').read_bytes())
assert w['T0'] == [w['T1']]
requests = json.loads((job/'professional-service/client-records.json').read_bytes())
assert len(requests) == 2 and all(r['delivered'] for r in requests)
for name in ('join_change_check', 'window_alignment'):
    target = out/name
    target.mkdir()
    os.environ['R04_OUTPUT'] = str(target)
    # Keep the original grader unchanged. Scope the old relative name to this output only.
    if name == 'join_change_check':
        (out/'M05-R06JOINCHANGE2').symlink_to(job)
    runpy.run_module('rua_r06m.'+name,run_name='__main__')
