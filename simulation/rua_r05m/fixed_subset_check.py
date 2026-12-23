"""Read-only fixed Git archive acquisition/member verification, no peer code execution."""
import hashlib,json,os,subprocess,tarfile
from pathlib import Path

def main(cache,destination,ref,prefix):
    dest=Path(destination);dest.mkdir(exist_ok=False)
    def blob(name):
        return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+prefix+'/'+name])
    archive=blob('subset.tar.xz');manifest=blob('originals.sha256')
    (dest/'evidence.tar.xz').write_bytes(archive);(dest/'originals.sha256').write_bytes(manifest)
    checks={line[66:]:line[:64] for line in manifest.decode().splitlines() if line}
    with tarfile.open(dest/'evidence.tar.xz') as t:
        members=t.getmembers();names=[m.name for m in members if m.isfile()];assert len(names)==len(set(names))
        unmanifested={}
        for m in members:
            assert m.isfile() or m.isdir()
            assert not m.name.startswith('/') and '..' not in Path(m.name).parts
            if m.isfile():
                digest=hashlib.sha256(t.extractfile(m).read()).hexdigest()
                if m.name in checks:assert digest==checks[m.name]
                else:unmanifested[m.name]=digest
        t.extractall(dest/'raw')
    out=dict(contributor='Monitor',peer_fixed=ref,prefix=prefix,archive_sha256=hashlib.sha256(archive).hexdigest(),bytes=len(archive),verified_members=len(names)-len(unmanifested),git_bound_not_original_manifest=unmanifested,original_manifest_files=len(checks),unprovided_original_files=len(set(checks)-set(names)),model_calls=0,physical_integrations=0,scope='Fixed Git subset exact member checks; missing originals disclosed, no peer verification code used and no outcome certification.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
