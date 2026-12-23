"""Preserve a terminal original locally when the existing remote copy is unavailable."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile


def main(root,unit):
    root=Path(root).resolve()
    state=subprocess.check_output(['systemctl','--user','show',unit,'-p','ActiveState','--value'],text=True).strip()
    assert state in ('inactive','failed')
    assert (root/'events.json').exists()
    events=json.loads((root/'events.json').read_bytes())
    out=Path(os.environ['R04_OUTPUT'])
    files={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
           for p in sorted(root.rglob('*')) if p.is_file()}
    assert files
    archive=out/'originals.tar.xz'
    with tarfile.open(archive,'x:xz',preset=3) as t:
        for name in files:t.add(root/name,arcname=root.name+'/'+name,recursive=False)
    with tarfile.open(archive) as t:
        members=[m for m in t.getmembers()if m.isfile()]
        assert len(members)==len(files)
        for member in members:
            name=str(Path(member.name).relative_to(root.name))
            assert hashlib.sha256(t.extractfile(member).read()).hexdigest()==files[name]
    assert files=={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in sorted(root.rglob('*'))if p.is_file()}
    (out/'original.sha256').write_text(''.join(digest+'  '+name+'\n'for name,digest in files.items()))
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',run=root.name,
        source=str(root),unit=unit,actual_unit_state=state,termination=events['termination'],
        original_files=len(files),original_bytes=sum((root/n).stat().st_size for n in files),
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),archive_bytes=archive.stat().st_size,
        every_archive_member_verified=True,original_tree_unchanged=True,
        remote_second_copy_verified=False,model_calls=0,physics_steps=0,
        scope='Local terminal byte-preservation only, no outcome success, unknown reconciliation, '
              'remote durability or service-release claim. Large archive stays local under storage rules.'),indent=2))
    print('terminal originals archived locally and every member verified; remote copy remains unverified')


if __name__=='__main__':main(*sys.argv[1:])
