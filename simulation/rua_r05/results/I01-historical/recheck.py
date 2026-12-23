"""Stage only authenticated fixture bytes under a temporary working directory."""
from pathlib import Path
import sys,os,unittest,json,tempfile
from hashlib import sha256
base=Path(__file__).resolve().parents[1]
def sources():
    for i,ns in [(2,range(20,24)),(3,range(23,26)),(4,[])]:
        a=json.loads((base/f'S00{i}-inventory.json').read_bytes())
        for r in a['files']:
            k=r['path']
            if k in {f'{n}.wire' for n in ns} or (i==4 and k in ('4b5f7ff873bb44b5866cd5b63e10d759.jsonl','evaluation/a11.jsonl')):
                yield 0,a['raw_run']+'/'+k,r['sha256']
    a=json.loads((base/'S005-read-batch.json').read_bytes())
    for r in a['cases']:
        yield 0,a['run']+'/'+str(r['turn'])+'.response',r['response_sha256']
    a=json.loads((base/'S011/preview_counterfactual.json').read_bytes())
    for k,digest in a['hashes'].items():
        yield 1,a['original_run']+'/'+k,digest

def main():
    roots=[Path(x).resolve() for x in sys.argv[1:]]
    here=base.parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)/'hc/simulation'
        (Path(tmp)/'R01').symlink_to((here/'../../R01').resolve(),target_is_directory=True)
        path=work/'runs'
        for index,k,digest in sources():
            blob=(roots[index]/k).read_bytes()
            if sha256(blob).hexdigest()!=digest:raise ValueError(k)
            out=path/k
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(blob)
            print(digest,k,flush=True)
        os.environ['R05_S011_RUNS']=str(path)
        sys.path[:0]=[str(Path(x).resolve()) for x in sys.path]+[str(here)]
        for name in ('r03c_child.py','r03c_data'):
            (work/name).symlink_to(here/name)
        os.chdir(work)
        try:
            suite=unittest.defaultTestLoader.discover(str(here/'rua_r05'),pattern='test_*.py')
            result=unittest.TextTestRunner(verbosity=2).run(suite)
            if not result.wasSuccessful() or result.skipped or result.testsRun<186:raise SystemExit(1)
        finally:os.chdir(here)

if __name__=='__main__':main()
