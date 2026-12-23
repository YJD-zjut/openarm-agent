"""Fetch fixed peer Git blobs and independently verify archives, no experiments."""
import hashlib,json,os,subprocess,tarfile
from pathlib import Path

def main(cache,destination):
    cache=Path(cache);dest=Path(destination);dest.mkdir(exist_ok=True)
    ref='001b4a1a';prefix='simulation/rua_r05/results/I01-34/'
    manifest=json.loads((dest/'manifest.json').read_text());verified=[]
    for key,row in manifest.items():
        if not isinstance(row,dict) or 'files' not in row:continue
        archive=dest/(key+'.tar.xz')
        if not archive.exists():
            raw=subprocess.check_output(['git','-c','gc.auto=0','-C',str(cache),'show',ref+':'+prefix+archive.name]);archive.write_bytes(raw)
        assert archive.stat().st_size==row['size'] and hashlib.sha256(archive.read_bytes()).hexdigest()==row['sha256']
        with tarfile.open(archive) as t:
            members=[x for x in t.getmembers() if x.isfile()]
            assert {x.name for x in members}==set(row['files'])
            for x in t.getmembers():assert not x.issym() and not x.islnk() and not x.name.startswith('/') and '..' not in Path(x.name).parts
            for x in members:assert hashlib.sha256(t.extractfile(x).read()).hexdigest()==row['files'][x.name]
            t.extractall(dest/'raw')
        verified.append(dict(package=key,files=len(members),bytes=row['size'],sha256=row['sha256']));print(key,len(members),'verified',flush=True)
    assert len(verified)==7 and sum(x['files'] for x in verified)==140
    out=dict(contributor='Monitor',peer_fixed=ref,manifest_sha256=hashlib.sha256((dest/'manifest.json').read_bytes()).hexdigest(),packages=verified,model_calls=0,physical_integrations=0,scope='Independent standard-library exact archive/member checks only, not scientific outcome verification or claim full episodes supplied. No Scientist check.py executed.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
