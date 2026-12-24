"""Two registered developer fixtures, not autonomous replicates."""
import numpy as np
from pathlib import Path
import os,json,hashlib,subprocess,tarfile
out=Path(os.environ['R04_OUTPUT'])
src=Path.home()/'evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4'
ssh=['ssh','-T','-oRemoteCommand=none','-oBatchMode=yes','evorua']
remote='/data/vla/YJD_rua/experiments-lite/'+out.name+'-B01'
subprocess.run(ssh+['umask 077; mkdir '+remote],check=True)
result={}
with np.load(src/'physics.npz',allow_pickle=False) as ref,tarfile.open(out/'physical.tar.xz','x:xz') as tar:
    for job in ['M04-B01A','M04-B01D']:
        rid=(out.parent/job/'log').read_text().split()[0]
        d=Path('runs')/rid
        assert d.exists() and (out.parent/job/'exit').read_text().strip().endswith(' 0')
        with np.load(d/'physics.npz',allow_pickle=False) as z:
            k=int((ref['time']<=8.876000001).sum())
            matches={key:np.array_equal(ref[key][:k],z[key][:k]) for key in ('time','qpos','qvel','ctrl')}
            assert all(matches.values())
        cc=lambda p:json.loads((p/'contacts.json').read_bytes())[:k]
        assert cc(src)==cc(d)
        paths=sorted(x for x in d.rglob('*') if x.is_file())
        manifest=out/(job+'.sha256')
        manifest.write_text(''.join(hashlib.sha256(x.read_bytes()).hexdigest()+'  '+str(x.relative_to(d))+'\n' for x in paths))
        for f in paths:
            if f.suffix in ('.json','.png') or f.name=='physics.npz':tar.add(f,arcname=str(f))
        subprocess.run(['rsync','-a','-e','ssh -T -oRemoteCommand=none',str(d)+'/',str(manifest),'evorua:'+remote+'/'+rid+'/'],check=True)
        subprocess.run(ssh+['cd '+remote+'/'+rid+' && sha256sum -c --quiet '+manifest.name],check=True)
        result[job]=dict(run=rid,matching_samples=k,arrays=matches,contacts=True,mirror_files=len(paths))
print(result)
(out/'audit.json').write_text(json.dumps(result,indent=2))
