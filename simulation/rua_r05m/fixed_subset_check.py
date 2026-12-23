"""Read-only fixed Git archive acquisition/member verification, no peer code execution."""
import hashlib,json,os,re,subprocess,tarfile
from pathlib import Path

def main(cache,destination,ref,prefix,archive_name='subset.tar.xz',manifest_name='originals.sha256',manifest_mode='archive'):
    if manifest_mode not in ('archive','run_relative'):raise ValueError('manifest mode')
    if any(Path(n).name!=n for n in (archive_name,manifest_name)):raise ValueError('blob filename')
    dest=Path(destination);dest.mkdir(exist_ok=False)
    def blob(name):
        return subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':'+prefix+'/'+name])
    archive=blob(archive_name);manifest=blob(manifest_name)
    (dest/'evidence.tar.xz').write_bytes(archive);(dest/'originals.sha256').write_bytes(manifest)
    checks={line[66:]:line[:64] for line in manifest.decode().splitlines() if line}
    with tarfile.open(dest/'evidence.tar.xz') as t:
        members=t.getmembers();names=[m.name for m in members if m.isfile()];assert len(names)==len(set(names))
        unmanifested={};provided=set()
        run_root=None
        if manifest_mode=='run_relative':
            # Job logs can accompany a single original run. They are bound
            # by the fixed Git archive, not by the run's original manifest.
            roots={Path(n).parts[0] for n in names if re.fullmatch('[0-9a-f]{32}',Path(n).parts[0])}
            assert len(roots)==1
            run_root=roots.pop()
        for m in members:
            assert m.isfile() or m.isdir()
            assert not m.name.startswith('/') and '..' not in Path(m.name).parts
            if m.isfile():
                digest=hashlib.sha256(t.extractfile(m).read()).hexdigest()
                key=(str(Path(*Path(m.name).parts[1:]))
                     if manifest_mode=='run_relative' and Path(m.name).parts[0]==run_root else m.name)
                if key in checks:
                    assert digest==checks[key]
                    provided.add(key)
                else:unmanifested[m.name]=digest
        t.extractall(dest/'raw')
    out=dict(contributor='Monitor',peer_fixed=ref,prefix=prefix,archive_name=archive_name,manifest_name=manifest_name,manifest_mode=manifest_mode,archive_sha256=hashlib.sha256(archive).hexdigest(),bytes=len(archive),verified_members=len(names)-len(unmanifested),git_bound_not_original_manifest=unmanifested,original_manifest_files=len(checks),unprovided_original_files=len(set(checks)-provided),model_calls=0,physical_integrations=0,scope='Fixed Git subset exact member checks; missing originals disclosed, no peer verification code used and no outcome certification.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
