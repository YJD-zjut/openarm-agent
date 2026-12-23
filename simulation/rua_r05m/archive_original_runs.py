"""Copy registered immutable original runs to an authorized second host."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def main(host, remote, specs):
    output=Path(os.environ['R04_OUTPUT'])
    assert re.fullmatch(r'/data/vla/YJD_rua/experiments-lite/R05M-[A-Z0-9-]+',remote)
    manifests=[]
    for arg in specs:
        binding,path=arg.split('=',1);label,source=binding.split(':',1)
        assert re.fullmatch(r'[A-Z0-9-]+',label)and re.fullmatch(r'[a-f0-9]{7,40}',source)
        root=Path(path).resolve(strict=True)
        assert re.fullmatch(r'[a-f0-9]{32}',root.name)
        files=[]
        for p in sorted(root.rglob('*')):
            if not p.is_file():continue
            assert not p.is_symlink()
            name=str(p.relative_to(root));assert '\n'not in name
            files.append(dict(name=name,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        assert files
        manifest=output/(label+'.sha256')
        manifest.write_text(''.join(row['sha256']+'  '+row['name']+'\n'for row in files))
        manifests.append(dict(label=label,run=root.name,source=source,root=str(root),
                              files=files,manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest()))
    create='import pathlib,sys\np=pathlib.Path(sys.argv[1]);p.mkdir(exist_ok=False)\nprint(str(p))\n'
    subprocess.run(['ssh','-T','-o','RemoteCommand=none','-o','BatchMode=yes',host,
                    'python3','-',remote],input=create.encode(),check=True)
    for entry in manifests:
        dest=remote+'/'+entry['run']+'/'
        subprocess.run(['rsync','-a','-e','ssh -T -o RemoteCommand=none -o BatchMode=yes',
                        entry['root']+'/',host+':'+dest],check=True)
        subprocess.run(['rsync','-a','-e','ssh -T -o RemoteCommand=none -o BatchMode=yes',
                        str(output/(entry['label']+'.sha256')),host+':'+dest+'original.sha256'],check=True)
        verify=('import pathlib,hashlib,sys\n'
                'p=pathlib.Path(sys.argv[1]);manifest=p.joinpath("original.sha256").read_bytes()\n'
                'assert hashlib.sha256(manifest).hexdigest()==sys.argv[2]\n'
                'count=0\n'
                'for line in manifest.decode().splitlines():\n'
                ' h,name=line.split("  ",1);assert hashlib.sha256((p/name).read_bytes()).hexdigest()==h,name;count+=1\n'
                'print("verified",count,"original files")\n')
        verified=subprocess.check_output(['ssh','-T','-o','RemoteCommand=none','-o','BatchMode=yes',
            host,'python3','-',dest,entry['manifest_sha256']],input=verify.encode()).decode()
        entry['remote']=dest;entry['verification']=verified.strip()
        print(entry['label'],entry['run'],verified.strip(),flush=True)
    (output/'audit.json').write_text(json.dumps(dict(contributor='Monitor',purpose='Second-copy verification',
        originals=manifests,model_calls=0,physical_integrations=0,
        scope='Byte-exact registered run copies only. No model weights, regeneration or overwritten old archive. First and second copies retained.'),indent=2))


if __name__=='__main__':main(sys.argv[1],sys.argv[2],sys.argv[3:])
