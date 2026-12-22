"""Build a portable review subset, and check recomputation without desktop paths."""
import json,sys,tarfile,tempfile
from pathlib import Path
from hashlib import sha256
from rua_r05.receipt_results import batch
from rua_r05.signal_trial import LOW_NATIVE,REPAIRED_CASES
from rua_r05.signal_history import check,one
from rua_r05.check_review_pack import check as check_pack
from r02_pack import pack,restore

HERE=Path(__file__).resolve().parent
def selected():
    for directory,cases,profile in [(HERE.parent/'D058-065',REPAIRED_CASES,'none'),(HERE,LOW_NATIVE,'low')]:
        raw=json.loads((directory/'results.json').read_bytes())
        rows=[z for z in raw if z['native_read']]
        check(len(rows)==6,'expected native cases')
        yield rows,{z['tag']:cases[z['tag']] for z in rows},profile

def build(base,dest):
    with tempfile.TemporaryDirectory() as name:
        root=Path(name)
        for rows,_,profile in selected():
            for z in rows:
                src=base/'runs'/z['run']
                dst=root/src.name
                meta=base/'runs'/('g-attempt-'+z['tag'])
                (root/meta.name).write_bytes(meta.read_bytes())
                check(sha256(one(src.glob('?'*32+'.jsonl')).read_bytes()).hexdigest()==z['verified']['ledger'],'ledger')
                pack(src,dst)
                for key in ['0.npz','frame-20.npz','evaluation/a11.jsonl']:
                    (dst/key).parent.mkdir(exist_ok=True)
                    (dst/key).write_bytes((src/key).read_bytes())
        with tarfile.open(dest,'x:xz',preset=2) as tar:
            tar.add(root,arcname='runs')

def review(path):
    info=check_pack(path)
    output={}
    with tempfile.TemporaryDirectory() as name:
        base=Path(name)
        with tarfile.open(path,'r:xz') as tar:
            for f in tar:
                if f.isdir():continue
                dst=base/f.name
                check(f.isfile() and dst.resolve().is_relative_to(base),'path')
                dst.parent.mkdir(exist_ok=True,parents=True)
                with dst.open('xb') as stream:stream.write(tar.extractfile(f).read())
        jobs=base/'runs/r05-jobs'
        jobs.mkdir()
        for rows,cases,profile in selected():
            versions=set()
            for z in rows:
                root=base/'runs'/z['run']
                restore(root,root)
                # Recreate the locator only. The original absolute path would read
                # the source dataset and falsely validate a deficient handoff.
                (jobs/(z['tag']+'.log')).write_text(str(root)+'\n')
                versions.add(json.loads((base/'runs'/('g-attempt-'+z['tag'])).read_bytes())['code'])
            code=one(versions)
            check(code.startswith('4fc693c7' if profile=='low' else 'c38f31f3'),'version')
            result=batch(base,code,cases)
            check(result==rows,'recomputation')
            output[profile]=dict(code=code,runs=[z['run'] for z in rows])
    return dict(sha256=sha256(path.read_bytes()).hexdigest(),size=path.stat().st_size,
                checked=info['matched_files'],omitted=len(info['unavailable']),recomputed=output)

if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)==3:build(Path(sys.argv[2]),path)
    print(json.dumps(review(path),indent=2))
