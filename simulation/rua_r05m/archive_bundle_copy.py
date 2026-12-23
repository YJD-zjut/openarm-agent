"""Copy an existing evidence bundle to a new second-copy directory and read hashes back."""
import hashlib,json,os,subprocess
from pathlib import Path

def main(source,remote):
    p=Path(source).resolve(strict=True);sha=hashlib.sha256(p.read_bytes()).hexdigest()
    code='from pathlib import Path\nimport sys\nPath(sys.argv[1]).mkdir(exist_ok=False)\n'
    subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','evorua','python3','-',remote],input=code.encode(),check=True)
    subprocess.run(['rsync','-a','-e','ssh -T -o BatchMode=yes -o RemoteCommand=none',str(p),'evorua:'+remote+'/'],check=True)
    verify='from pathlib import Path\nimport sys,hashlib,json\np=Path(sys.argv[1]);print(json.dumps(dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())))\n'
    receipt=json.loads(subprocess.check_output(['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','evorua','python3','-',remote+'/'+p.name],input=verify.encode()))
    assert receipt['sha256']==sha and receipt['bytes']==p.stat().st_size
    out=dict(contributor='Monitor',source=str(p),remote=remote+'/'+p.name,sha256=sha,bytes=p.stat().st_size,remote_readback=receipt,model_calls=0,physical_integrations=0,scope='Exact existing compact raw bundle second copy only. Not an entire high-frequency run, model rerun or scientific verification.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('existing bundle second copy verified')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
