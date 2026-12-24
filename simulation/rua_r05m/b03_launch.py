"""Stage same A17 worker, only candidate linear attention kernel delegation differs."""
import hashlib,io,json,os,subprocess,tarfile
from pathlib import Path
out=Path(os.environ['R04_OUTPUT'])
base=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
ssh=['ssh','-T','-oBatchMode=yes','-oRemoteCommand=none','evorua']
old='/data/vla/YJD_rua/experiments-lite/R05M-M03-S31'
src=json.loads((out.parent/'M05-START19/launch.json').read_bytes())['services'][0]['files']
wires=json.loads((out.parent/'M03-B03A/audit.json').read_bytes())
script=subprocess.check_output(ssh+['cat '+old+'/run.sh'])
assert sha(script)==src['run.sh']
for i,gpu in enumerate((1,3)):
    tag='R05M-M03-S'+str(32+i)
    path=old.replace('S31',tag[-3:])
    port=19040+gpu
    code=script.decode().replace('S31',tag[-3:]).replace('gpu0','gpu'+str(gpu)).replace('-i 0','-i '+str(gpu)).replace('DEVICES=0','DEVICES='+str(gpu)).replace('DEVICE_ID=0','DEVICE_ID='+str(gpu)).replace('--gpu 0 --port 19040',f'--gpu {gpu} --port {port}')
    files={'b03_control.py':(base/'b03_control.py').read_bytes()}
    if i:
        for name in ('delta_sequence','delta_sequence_worker','hybrid_prefill'):
            files['code/rua_r05m/'+name+'.py']=(base/(name+'.py')).read_bytes()
        code=code.replace('rua_r05m/worker.py','rua_r05m/delta_sequence_worker.py')
    files['run.sh']=code.encode()
    files['watch.sh']=f"""set -eu
umask 077
cd {path}
exec >>watch.log 2>&1
test ! -e watch.start
echo "$(date -Ins) $$ $TMUX" >watch.start
trap 'rc=$?;echo "$(date -Ins) $rc" > watch.exit' EXIT
export PYTHONPATH=$PWD/code:/data/vla/YJD_rua/tmp
/data/vla/YJD_rua/envs/vlm-s9/bin/python b03_control.py
""".encode()
    manifest={k:v for k,v in src.items() if k.startswith('code/')}
    manifest.update({k:sha(v) for k,v in files.items()})
    files['files.sha256']=''.join(f'{v}  {k}\n' for k,v in manifest.items()).encode()
    files['request.json']=json.dumps(dict(id=tag,port=port,gpu=gpu,wires=wires,
        source=json.loads((out/'request').read_bytes())['source'],files=manifest),indent=2).encode()
    packet=io.BytesIO()
    with tarfile.open(fileobj=packet,mode='w') as t:
        for k,v in files.items():
            m=tarfile.TarInfo(k);m.size=len(v);m.mode=0o600;t.addfile(m,io.BytesIO(v))
    subprocess.run(ssh+[f'umask 077;mkdir {path} && cd {path} && cp -r {old}/code . && tar xf - && sha256sum -c --quiet files.sha256 && tmux -L rua05m new-session -d -s {tag} "bash {path}/run.sh" && tmux -L rua05m new-session -d -s {tag}-watch "bash {path}/watch.sh"'],input=packet.getvalue(),check=True)
    print('staged',tag,flush=True)
