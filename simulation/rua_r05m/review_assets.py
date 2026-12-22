"""Independent stale-writer counterexample. Source from fixed Scientist blob."""
import importlib.util,subprocess,tempfile,hashlib,json
from pathlib import Path
repo=Path.home()/'evorua-sim-runtime/R04M-sources/b2a069b/gitcache'
rev='2003d63c44b6394955943ab4334110771e7dbeaa'
raw=subprocess.check_output(['git','-C',str(repo),'show',rev+':simulation/rua_r05/assets.py'])
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);f=p/'assets.py';f.write_bytes(raw)
 spec=importlib.util.spec_from_file_location('independent_assets',f);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 target=p/'journal.jsonl'
 a=m.Assets(target);a.put('first',{'measured':False},{'run':'one'})
 b=m.Assets(target);assert b.read('first')['current']['authority']=='historical data only'
 # Two existing sessions, single-threaded deterministic sequence, same optional file.
 c=m.Assets(target)
 b.put('second',1,{'run':'two'})
 c.put('third',2,{'run':'three'})
 rows=list(map(json.loads,target.read_text().splitlines()))
 assert [r['revision'] for r in rows]==[1,2,2]
 try:m.Assets(target)
 except ValueError as exc:assert str(exc)=='asset journal sequence'
 else:raise AssertionError('duplicate revision accepted on reopen')
 print(json.dumps(dict(version=rev,source_sha256=hashlib.sha256(raw).hexdigest(),revisions=[r['revision'] for r in rows],risk='overlapping writers to same optional journal; normal single-writer use not contradicted',reopen='rejects duplicate revisions, does not silently promote experience')))
