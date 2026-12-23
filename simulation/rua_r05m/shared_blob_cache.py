"""Fetch exact small Git blobs via GitHub contents API into an existing object cache."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main(cache):
    ref='b8c1e9762f316d5fd19268d4bdff85bca13445e0'
    paths=['simulation/rua_r05m/'+n for n in ('semantic_view.py','semantic_view_test.py',
           'guard_feedback.py','evidence.py','body_geometry.py','views_trial.py')]
    paths.append('simulation/r04a_arguments.py')
    rows=[]
    for path in paths:
        line=subprocess.check_output(['git','-C',cache,'ls-tree',ref,'--',path],text=True).strip()
        assert line.split('\t')[1]==path
        expected=line.split()[2]
        raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/'+path+'?ref='+ref,
                                     '-H','Accept: application/vnd.github.raw+json'])
        actual=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        assert actual==expected
        stored=subprocess.check_output(['git','-C',cache,'hash-object','-w','--stdin'],input=raw).decode().strip()
        assert stored==expected
        rows.append(dict(path=path,bytes=len(raw),git_blob_sha1=actual,sha256=hashlib.sha256(raw).hexdigest()))
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(dict(
        contributor='Monitor',fixed=ref,files=rows,model_calls=0,physics_steps=0,
        scope='Exact commit tree-verified source bytes cached only. No branch/worktree/ref changes, '
              'no test or capability claim, no model/physical replay. Existing original acquisition job retained.'),indent=2))
    print('seven fixed source blobs verified and cached; original worktrees unchanged')


if __name__=='__main__':main(sys.argv[1])
