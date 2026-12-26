"""Offline reconstruction in a temporary folder, no inference or physical steps."""
import json,sys,tarfile,tempfile,shutil
from hashlib import sha256
from pathlib import Path
from rua_r06.reconcile import check
from rua_r06.visual_trace import trace
from rua_r06.watch_contact import audit
from rua_r06.score_signal import score


def verify(out):
    refs={k:h for h,k in (l.split('  ',1) for l in (out/'originals.sha256').read_text().splitlines())}
    archive=out/'subset.tar.xz'
    check(sha256(archive.read_bytes()).hexdigest()==(out/'subset.sha256').read_text().split()[0],'archive digest')
    with tempfile.TemporaryDirectory() as temp:
        dest=Path(temp)
        with tarfile.open(archive) as t:
            for entry in t:
                name=entry.name
                check(entry.isfile() and '..' not in Path(name).parts and not Path(name).is_absolute(),'name')
                path=dest/name
                path.parent.mkdir(parents=True,exist_ok=True)
                raw=t.extractfile(entry).read()
                check(sha256(raw).hexdigest()==refs[name],'member')
                with path.open('xb') as f:f.write(raw)
        root,=[p for p in dest.iterdir() if p.is_dir() and len(p.name)==32]
        for p in [*out.glob('r05-frame-*.npz'),*out.glob('r06-opinion/*')]:
            key=p.relative_to(out)
            check(sha256(p.read_bytes()).hexdigest()==refs[root.name+'/'+str(key)],'source')
            (root/key).parent.mkdir(parents=True,exist_ok=True)
            if (root/key).exists():check((root/key).read_bytes()==p.read_bytes(),'duplicate')
            else:shutil.copyfile(p,root/key)
        measured=score(root)
        check(measured==json.loads((out/'score.json').read_bytes()),'score')
        if (measured.get('opinion') or {}).get('status')=='frame':
            return dict(frame_turns=measured['frame_turns'],ready_vs_return_ms=measured['ready_vs_return_ms'])
        if (measured.get('opinion') or {}).get('status')!='advice':return dict(review='missing')
        return dict(trace=trace(root),contact=audit(root))


if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1])),indent=2,allow_nan=False))
