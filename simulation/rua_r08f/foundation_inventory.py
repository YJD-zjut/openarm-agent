"""Verify sealed local evidence, including counterexamples. No episode or authority.

Run from simulation with the local simulation/runs archive mounted (never needs
network). Only a compact inventory travels with Git. Paths differ across the
original studies. No modification, "recovery" or overwriting of originals.
"""
import hashlib
import json
from pathlib import Path
import re

BASE=Path('rua_r08f')
RAW=Path('runs')


def path_for(parent, name):
    path=Path(name)
    if path.is_absolute() or '..' in path.parts:
        raise ValueError(name)
    if path.parts[0]=='runs':
        return path
    if parent.name=='F007':
        return RAW/'r08-jobs'/'R08F007'/path
    if parent.parent.name=='OF064-067':
        return RAW/'r08-jobs'/('R08OF'+parent.name)/path
    return RAW/path


def digest(path):
    value=hashlib.sha256()
    count=0
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            value.update(b)
            count+=len(b)
    return value.hexdigest(),count


def verify():
    scans={}
    records={}
    mismatches=[]
    refs=0
    for f in sorted(BASE.rglob('originals.sha256')):
        common=f.parent
        lines=f.read_text().splitlines()
        if not lines:
            raise ValueError('empty '+str(f))
        size=0
        for line in lines:
            expected, name=line.split('  ',1)
            if not re.fullmatch('[a-f0-9]{64}',expected):
                raise ValueError('sha256 format '+str(f))
            path=path_for(common,name)
            if path not in scans:
                try:
                    scans[path]=digest(path)
                except OSError as e:
                    scans[path]=(type(e).__name__,0)
            actual,n=scans[path]
            if actual!=expected:
                mismatches.append([str(common),str(path),actual])
            refs+=1
            size+=n
        records[str(common.relative_to(BASE))]=dict(count=len(lines),bytes=size,manifest_sha=digest(f)[0])
    if not records:
        raise RuntimeError('missing studies')
    return dict(scope='Local originals.sha256 manifests, not counts of tasks, runs or independent trials.',
                unique_paths=len(scans),total_bytes=sum(n for _,n in scans.values()),
                references=refs,failures=mismatches,manifests=records)


if __name__=='__main__':
    summary=verify()
    print(json.dumps(summary,indent=1,sort_keys=True))
    if summary['failures']:
        raise SystemExit(1)
