"""Preserve a compact, byte-verified original evidence subset. No simulator."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(jobs, runs):
    output = Path(os.environ['R04_OUTPUT'])
    stage = output/'originals'
    stage.mkdir()
    manifest = {}
    for tag in ['M04-D07','M04-D08','M04-D09','M04-D10']:
        audit = json.loads((jobs/'M04-POST10'/tag/'audit.json').read_bytes())
        original = runs/audit['run']
        checks = {}
        for line in (jobs/'M04-POST10'/tag/'original.sha256').read_text().splitlines():
            expected, name = line.split('  ', 1)
            path = original/name
            assert path.is_file() and sha(path) == expected, name
            checks[name] = expected
        names = ['config.json','layout.json','physics.npz','operations.json',
                 'contacts.json','stages.json','developer_calls.json',
                 'stream.jsonl','intervention.json','fixture.jsonl']
        for name in names:
            path = original/name
            assert name in checks
            dst = stage/audit['run']/name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dst)
        frames = []
        for row in audit['pixels']:
            if abs(row['sim_s']-2.2) >= 1e-6:
                continue
            digest = row['image_sha256']
            path = jobs/'M01-P12/images'/(digest+'.png')
            assert sha(path) == digest
            dst = stage/audit['run']/(row['camera']+'-2.2s-original.png')
            shutil.copyfile(path, dst)
            frames.append(dict(camera=row['camera'],sim_s=row['sim_s'],
                               snapshot_id=row['snapshot_id'],sha256=digest))
        assert len(frames) == 2
        manifest[tag] = dict(run=audit['run'],source=audit['source'],
            complete_original_files=len(checks),full_original_checks=checks,
            selected_names=names,unmarked_images=frames,
            local_original='openarm-agent/simulation/runs/'+audit['run'],
            backup='Not verified. School server unavailable as reported by Owner.',
            omitted='Full RGB-D packets, solve gzip and extra frames remain at original path.')
    archive = output/'originals.tar.xz'
    with tarfile.open(archive, 'w:xz') as tar:
        for p in sorted(stage.rglob('*')):
            if p.is_file():
                tar.add(p, arcname=str(p.relative_to(stage)), recursive=False)
    contents = {}
    with tarfile.open(archive, 'r:xz') as tar:
        for entry in tar.getmembers():
            raw = tar.extractfile(entry).read()
            assert raw == (stage/entry.name).read_bytes()
            contents[entry.name] = dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    audit = dict(contributor='Monitor',executor='Monitor',independent_reviewer=None,
        scope='Original subset only. No extra model calls or physical steps.',
        runs=manifest,archive_sha256=sha(archive),archive_bytes=archive.stat().st_size,
        members=contents)
    (output/'audit.json').write_text(json.dumps(audit,indent=2,allow_nan=False))
    print('verified',len(contents),'original members',audit['archive_bytes'],'archive bytes')


if __name__ == '__main__':
    main(*map(Path,sys.argv[1:]))
