from pathlib import Path
import hashlib,json,tarfile,re
dest=Path('rua_r05/results/I01-34')
dest.mkdir(exist_ok=True)
table={}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pack(name,files,root):
    fn=dest/(name+'.tar.xz')
    hashes={}
    with tarfile.open(fn,'w:xz',preset=3) as t:
        for p in sorted(set(files)):
            assert not p.is_symlink() and p.is_file(),p
            key=str(p.relative_to(root))
            assert '..' not in p.relative_to(root).parts
            hashes[key]=digest(p)
            t.add(p,arcname=key,recursive=False)
    with tarfile.open(fn) as t:
        assert {f.name:hashlib.sha256(t.extractfile(f).read()).hexdigest() for f in t}==hashes
    table[name]=dict(sha256=digest(fn),size=fn.stat().st_size,files=hashes)
    print(name,len(hashes),fn.stat().st_size,flush=True)
for n,turns in {11:[9,10,45,46,47],12:[285,286,289],13:[29,30,138,139,190,191],14:[67,68],15:[8,9,23,25,26,27,30,31,32,33,34]}.items():
    tag=f'R05S0{n}'
    job,=Path('../..').glob(f'r05*/simulation/runs/r05-jobs/{tag}')
    r=Path((job/'log').read_text().splitlines()[0])
    base=r.parent
    ledger,=r.glob('?'*32+'.jsonl')
    files=[ledger,base/('g-attempt-'+tag),base/'r05-jobs'/tag/'log']
    files.extend(r/x for x in ['config.json','actual.xml','re_window.json','source.jsonl','control/audit.jsonl','evaluation/a11.jsonl','evaluation/trace.jsonl','evaluation/boundary.jsonl'])
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    snap=None
    for e in events:
        if e['kind']=='sample':snap=e
        if e['kind']=='preflight' and e['turn'] in turns:
            k=e['turn']; w=r/f'{k}.wire'
            assert digest(w)==e['wire']
            files.extend([w,r/f'{k}.response',r/f"{snap['source_index']}.npz"])
    assert len([p for p in files if p.suffix=='.wire'])==len(turns)
    for f in files:
        if f.suffix not in ['.npz','.xml'] and re.search(rb'(?i)(Bearer [A-Za-z0-9_.-]{12}|sk-[a-zA-Z0-9_-]{24}|ghp_[a-zA-Z0-9]{24})',f.read_bytes()):raise ValueError(f.name)
    pack(tag,files,base)
d=Path('runs/D080-085')
files=list(d.glob('R05D08[0-5].*'))
assert len(files)==18
for i in range(80,86):
    p=d/f'R05D0{i}'
    cfg=json.loads(p.with_suffix('.json').read_bytes())
    assert cfg['sha']==digest(p.with_suffix('.wire')) and cfg['response_sha']==digest(p.with_suffix('.response'))
pack('D080-085',files,d.parent)
root=Path('../../r02-int/simulation/runs/337b2a0503a149d8bbcad4a4103a078a').resolve()
pack('S004-parent',[root/'23.wire',root/'23.response'],root.parent)
(dest/'manifest.json').write_text(json.dumps(table,indent=2))
