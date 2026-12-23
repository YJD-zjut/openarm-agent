"""Read-only independent verification of the shared OpenArm adapter provenance."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main(cache, fixed):
    repo=Path(__file__).resolve().parents[2]
    common=subprocess.check_output(['git','-C',str(repo),'rev-parse','--path-format=absolute','--git-common-dir'],text=True).strip()
    env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_ALTERNATE_OBJECT_DIRECTORIES=str(Path(common)/'objects'))
    def show(version, path):
        return subprocess.check_output(['git','-C',str(cache),'show',version+':'+path],env=env)
    assert subprocess.check_output(['git','-C',str(cache),'rev-parse',fixed],text=True).strip()==fixed
    manifest=json.loads(show(fixed,'simulation/rua_r05/results/adapter-import/manifest.json'))
    rows=[]
    local=Path(__file__).resolve().parents[1]
    for entry in manifest['copied_exact']:
        path='simulation/'+entry['path']
        imported=show(fixed,path)
        original=show(entry['origin_commit'],path)
        assert imported==original and hashlib.sha256(imported).hexdigest()==entry['sha256']
        existing=local/entry['path']
        rows.append(dict(path=path,source=entry['origin_commit'],sha256=entry['sha256'],
                         current_monitor_same=existing.is_file()and existing.read_bytes()==imported))
    kernels=[]
    for name in manifest['body_kernel_files_unchanged']:
        path='simulation/'+name
        assert show(fixed,path)==show('eafdd2dd370f534e02c0ed125f991813eb95a559',path)
        kernels.append(path)
    entry='simulation/rua_r05/openarm_body_trial.py'
    raw=show(fixed,entry)
    tree=ast.parse(raw)
    cls,=[n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='BodyTask']
    bases=[ast.unparse(n)for n in cls.bases]
    assert bases==['BodyGeometryView','BarTask']
    assert all(isinstance(x,ast.Pass)for x in cls.body)
    output=dict(reviewer='Monitor',original_integration='Scientist',fixed_code=fixed,
        copied_exact=rows,unchanged_kernels=kernels,explicit_entry=entry,
        entry_sha256=hashlib.sha256(raw).hexdigest(),bases=bases,
        current_monitor_differences=[r['path']for r in rows if not r['current_monitor_same']],
        scope='Actual fixed source bytes, original author provenance, kernel preservation and explicit adapter wiring only. Existing Git object databases read without lazy network fetch. No imports, model calls or physical steps. Current Monitor differences are later candidates, not implicit integration failures or granted runtime behavior.')
    (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(output,indent=2))
    print('independently verified',len(rows),'exact imported files and',len(kernels),'unchanged kernels')
    print('later Monitor differences',output['current_monitor_differences'])


if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
