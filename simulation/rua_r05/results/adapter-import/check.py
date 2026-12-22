"""Exact imported Monitor module/kernel audit, no import of runtime or devices."""
import json,subprocess,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[3]
manifest=json.loads(Path(__file__).with_name('manifest.json').read_text())
for row in manifest['copied_exact']:
    local=root/row['path']
    original=subprocess.check_output(['git','show',row['origin_commit']+':simulation/'+row['path']],cwd=root)
    assert local.read_bytes()==original
    assert hashlib.sha256(original).hexdigest()==row['sha256']
for name in manifest['body_kernel_files_unchanged']:
    old=subprocess.check_output(['git','show','eafdd2dd370f534e02c0ed125f991813eb95a559:simulation/'+name],cwd=root)
    assert(root/name).read_bytes()==old,name
print('Exact Monitor files:',len(manifest['copied_exact']),'original body kernels:',len(manifest['body_kernel_files_unchanged']),'no execution/import/network')
