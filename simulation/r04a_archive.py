"""Copy minimum review evidence from a terminal diagnostic, retaining full manifest."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile


def main(tag):
    job=Path('runs/r04a-jobs')/tag
    if not (job/'end.json').is_file():
        raise ValueError('no terminal record')
    run=Path(json.loads((job/'run.json').read_bytes())['run'])
    out=Path('r04a_data')/tag
    out.mkdir(parents=True, exist_ok=False)
    manifest=[]
    for label,root in [('job',job),('run',run)]:
        for f in sorted(root.rglob('*')):
            if not f.is_file(): continue
            name=str(Path(label)/f.relative_to(root))
            raw=f.read_bytes()
            keep=f.suffix in ('.json','.png') or f.name=='physics.npz'
            row=dict(file=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),included=keep)
            if keep:
                p=out/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,p)
                assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
            manifest.append(row)
    (out/'manifest.json').write_text(json.dumps(dict(source_run=str(run),source_job=str(job.resolve()),
        custodian='Scientist desktop',independent_off_device_backup='not verified',
        files=manifest),indent=2))
    print(tag,len(manifest),sum(r['bytes'] for r in manifest),
          sum(r['bytes'] for r in manifest if r['included']))


def review(out):
    from evaluate import evaluate
    from rua_e.tasks import grade
    m=json.loads((out/'manifest.json').read_bytes())
    for row in m['files']:
        if row['included']:
            raw=(out/row['file']).read_bytes()
            if len(raw)!=row['bytes'] or hashlib.sha256(raw).hexdigest()!=row['sha256']:
                raise ValueError('archive integrity: '+row['file'])
    original=out/'run'
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'run';p.mkdir()
        for f in original.iterdir():
            if f.name!='evaluation.json':(p/f.name).symlink_to(f.resolve())
        result=evaluate(p)
        cfg=json.loads((original/'config.json').read_bytes())
        key,goal=cfg['case'].split('-')
        score=grade(key,goal,cfg,result)
    if score!=json.loads((out/'job/physical.json').read_bytes()):
        raise ValueError('physical score mismatch')
    return dict(manifest_entries=len(m['files']),included=sum(r['included'] for r in m['files']),
                strict_physical=score['physical'],source='original archived states and contacts, unchanged legacy criteria')


if __name__=='__main__':
    if sys.argv[1]=='--verify':print(json.dumps(review(Path(sys.argv[2])),indent=2))
    else:main(sys.argv[1])
