"""Post-exit only. Local full run stays intact. Verify a portable replay-free subset."""
import tarfile,hashlib,sys,json
from pathlib import Path


def pack(root,out,sidecars):
    files=sorted(p for p in root.rglob('*') if p.is_file())
    files.extend(sidecars)
    def name(p):return p.relative_to(root.parent).as_posix()
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    original={name(p):sha(p) for p in files}
    if len(original)!=len(files):raise ValueError('duplicate')
    (out/'originals.sha256').write_text(''.join(f'{h}  {f}\n' for f,h in original.items()))
    selected=set()
    for log in root.glob('?'*32+'.jsonl'):
        with log.open() as src:
            for event in map(json.loads,src):
                if event.get('kind')=='latest_window' and event['projected']:
                    selected.add(root/("r05-frame-%d.npz"%event['stages'][-1]['step']))
    if not selected.issubset(files):raise ValueError('projected frame unavailable')
    subset=[p for p in files if p.suffix==".npz" or p in selected or p.suffix in ('.response','.wire') or p.parent==root and (
        p.suffix in ('.jsonl','.json','.xml')) or name(p).endswith(('/control/audit.jsonl','/evaluation/a11.jsonl'))
        or p in sidecars]
    archive=out/'subset.tar.xz'
    with tarfile.open(archive,'x:xz',preset=4) as t:
        for p in subset:t.add(p,arcname=name(p),recursive=False)
    with tarfile.open(archive) as t:
        verified={m.name:hashlib.sha256(t.extractfile(m).read()).hexdigest() for m in t}
    if verified!={name(p):original[name(p)] for p in subset}:raise ValueError('subset')
    (out/'subset.sha256').write_text(sha(archive)+'  '+archive.name+'\n')
    print(len(files),len(subset),archive.stat().st_size)


if __name__=='__main__':
    root,out,*sidecars=map(Path,sys.argv[1:])
    pack(root,out,sidecars)
