"""Read only the scientist's listed raw members, before comparing controllers."""
import hashlib,json,os,sys,tarfile
from pathlib import Path

def verify(root):
    sha=lambda b:hashlib.sha256(b).hexdigest()
    archive=root/'motion.tar.xz'
    assert sha(archive.read_bytes())==(root/'motion.sha256').read_text().split()[0]
    lines=(root/'originals.sha256').read_text().splitlines()
    originals={k:s for s,k in [s.split(maxsplit=1) for s in lines]}
    assert len(lines)==len(originals)
    out=root/'read'
    out.mkdir()
    checked={}
    with tarfile.open(archive,'r:xz') as tf:
        for e in tf:
            p=Path(e.name)
            assert e.isfile() and e.name not in checked and not p.is_absolute() and '..' not in p.parts
            raw=tf.extractfile(e).read()
            assert e.name in originals and sha(raw)==originals[e.name],e.name
            checked[e.name]=sha(raw)
            (out/p).parent.mkdir(parents=True,exist_ok=True)
            with open(out/p,'xb') as f:f.write(raw)
            (out/p).chmod(0o400)
    return dict(originals=len(originals),selected=len(checked),checked=checked,
                files_sha=sha(archive.read_bytes()),missing=len(originals)-len(checked))

if __name__=='__main__':
    inventory={}
    for n in ('R08S005','R08T001A','R08T002'):
        row=verify(Path(sys.argv[1])/n)
        print(n,row['originals'],row['selected'],flush=True)
        inventory[n]=row
    Path(os.environ['R04_OUTPUT'],'coverage.json').write_text(json.dumps(inventory,indent=2))
