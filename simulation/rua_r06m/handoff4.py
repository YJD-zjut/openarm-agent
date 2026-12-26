"""Prepare minimal portable E04 evidence. No fetch, model, simulation or SSH."""
from pathlib import Path
import os, hashlib, json, tarfile, csv, re
out=Path(os.environ['R04_OUTPUT'])
raw=out.parent/'M05-R06RAW4'
manifest=out.parent/'M05-R06POST4/original.sha256'
proof=json.loads((raw/'verified.json').read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
def safe(b):
    assert not re.search(rb'(?i)(?:bearer [a-z0-9._-]{15,}|sk-[a-z0-9_-]{22,}|-----BEGIN .*PRIVATE KEY|api[_-]?key[" ]*[:=][" ]*[a-z0-9_-]{12,})',b)
idx=list(csv.DictReader((raw/'index.tsv').read_text().splitlines(),delimiter='\t'))
assert {r['path']:r['sha256'] for r in idx}=={l[66:].removeprefix('./'):l[:64] for l in manifest.read_text().splitlines()}
expected={r['path']:r for r in idx if r['in_compact_archive']=='1'}
assert len(idx)==266 and len(expected)==247
for f,k in [(raw/'raw.tar.xz','compact'),(raw/'index.tsv','index'),(manifest,'original_manifest')]:
    assert sha(f.read_bytes())==proof[k+'_sha256']
    (out/f.name).write_bytes(f.read_bytes())
journals=out.parent/'M05-R06E04/requests'
lookup={}
with tarfile.open(out/'raw.tar.xz','r|xz') as tf:
    for m in tf:
        row=expected.pop(m.name)
        assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts and str(Path(m.name))==m.name and m.size==int(row['bytes'])
        b=tf.extractfile(m).read()
        assert sha(b)==row['sha256']
        if m.name.endswith('.json'):safe(b)
        if m.name.endswith('.response.json'):
            lookup[int(m.name.split('.')[0])]=json.loads(b)['client_request_id']
assert not expected and set(lookup)==set(range(97)) and len(set(lookup.values()))==97
with tarfile.open(out/'journals.tar.xz','w:xz') as writer:
    for i,rid in sorted(lookup.items()):
        assert re.fullmatch('[0-9a-f]{32}',rid)
        p=journals/(rid+'.jsonl')
        b=p.read_bytes()
        safe(b)
        assert all(json.loads(l)['request_id']==rid for l in b.splitlines())
        writer.add(p,arcname='requests/'+p.name,recursive=False)
with tarfile.open(out/'journals.tar.xz','r|xz') as tf:
    assert {m.name:sha(tf.extractfile(m).read()) for m in tf}=={'requests/'+p.name:sha(p.read_bytes()) for p in journals.glob('*.jsonl')}
(out/'SHA256SUMS').write_text(''.join(sha((out/f).read_bytes())+'  '+f+'\n' for f in ['raw.tar.xz','journals.tar.xz','original.sha256','index.tsv']))
print(proof['run'],len(idx),247,len(lookup),proof['termination'])
