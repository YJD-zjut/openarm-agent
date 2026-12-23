"""Restore only original Git fixtures and their deduplicated image dependencies.

Run from simulation. No download, model generation, physics, test alteration,
overwrite of unequal files or change to sparse-checkout configuration.
"""
import hashlib,io,json,re,subprocess,tarfile
from pathlib import Path

REV='9c2950d4e4f06f9ea11e1dc3b90b1616df42a471'
TAGS=('31','61','62','63','64','65','84','101','102','103','104',
      '145','151','201','203','231')
repo=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
records={}

def restore(paths):
    selected=subprocess.check_output(['git','ls-tree','-r','--name-only',REV,'--',*paths],cwd=repo,text=True).splitlines()
    if not selected:return
    raw=subprocess.check_output(['git','archive',REV,'--',*selected],cwd=repo)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for entry in archive.getmembers():
            if entry.isdir():continue
            name=Path(entry.name)
            assert entry.isfile() and not name.is_absolute() and '..'not in name.parts
            value=archive.extractfile(entry).read();path=repo/name
            if path.exists():assert path.read_bytes()==value,('existing file differs',str(name))
            else:path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value)
            records[str(name)]=dict(size=len(value),sha256=hashlib.sha256(value).hexdigest())

paths=[f'simulation/r03c_data/R04S{n}' for n in TAGS]
paths += [p+'.json' for p in paths]
paths += ['simulation/r02_h_review/11871ad4ee2f47ea957915665a716703']
restore(paths)
images=set()
for n in TAGS:
    for f in (repo/f'simulation/r03c_data/R04S{n}').glob('*.wire.refs'):
        images.update(m.decode()+'.b64' for m in re.findall(rb'@R02PNG([0-9a-f]{64})@',f.read_bytes()))
restore(['simulation/r03c_data/'+n for n in sorted(images)])
out=dict(source_commit=REV,files=records,total_bytes=sum(x['size']for x in records.values()),
         physics_steps=0,model_generations=0,scope='Original Git fixture restoration only; not a historical experiment rerun.')
Path(__file__).with_name('complete-manifest.json').write_text(json.dumps(out,indent=2))
print(len(records),'original files verified,',out['total_bytes'],'bytes; no experimental execution')
