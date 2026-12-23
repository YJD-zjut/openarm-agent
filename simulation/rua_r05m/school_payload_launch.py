"""Launch one immutable four-query offline SAM batch in an independent school tmux."""
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tarfile


def main(inputs):
    inputs = Path(inputs)
    out = Path(os.environ['R04_OUTPUT'])
    dest = '/data/vla/YJD_rua/experiments-lite/R05M-M01-SAM11'
    ssh = ['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=15','evorua']
    files = {'input/'+f.name:f.read_bytes() for f in inputs.iterdir() if f.is_file()}
    manifest = json.loads(files['input/sam-manifest.json'])
    assert manifest['run_id']=='R05D143' and manifest['seed']==101
    assert len(manifest['cases'])==2 and sum(len(x['queries']) for x in manifest['cases'])==4
    assert manifest['score_threshold']==manifest['mask_threshold']==.5
    for case in manifest['cases']:
        assert hashlib.sha256(files['input/'+case['image']]).hexdigest()==case['image_sha256']
    probe = Path(__file__).with_name('sam3_probe.py')
    files['code/rua_r05m/sam3_probe.py'] = probe.read_bytes()
    source = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
    request = dict(id='R05M-M01-SAM11',launcher_source=source,
        input_source='417bab1fea6a1d27b5e8aba338f237131619815d',gpu=2,
        files={k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
        seed_adaptation='Scientist prepare omitted required seed; explicit101 reused from Monitor SAM03, no prior forward.',
        scope='Exactly four offline SAM3 queries, existing weights/FP32/eager thresholds .5/.5. '
              'All candidates retained, no language generation, task dispatch, physics, training or downloads.')
    files['request.json'] = json.dumps(request,indent=2).encode()
    script = '''set -euo pipefail
umask 077
d='''+shlex.quote(dest)+'''
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" >"$d/exit"' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP
test ! -e "$d/start"
exec 9>/data/vla/YJD_rua/runtime/s9c-gpu2.lock
flock -n 9
test "$(nvidia-smi -i 2 --query-gpu=memory.free --format=csv,noheader,nounits)" -ge 16384
echo "$(date -Ins) $$" >"$d/start"
cat /proc/self/cgroup >>"$d/start"
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$d/code"
cd "$d"
/data/vla/YJD_rua/envs/vlm-s9/bin/python - <<'VERIFY'
import hashlib,json
from pathlib import Path
r=json.loads(Path('request.json').read_text())
for name,digest in r['files'].items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,name
VERIFY
nvidia-smi --query-compute-apps=pid,gpu_uuid,used_memory --format=csv >"$d/gpu-before.csv"
/data/vla/YJD_rua/envs/vlm-s9/bin/python -m rua_r05m.sam3_probe "$d/input/sam-manifest.json" "$d/output"
nvidia-smi --query-compute-apps=pid,gpu_uuid,used_memory --format=csv >"$d/gpu-after.csv"
'''
    files['run.sh'] = script.encode()
    packet = io.BytesIO()
    with tarfile.open(fileobj=packet,mode='w') as t:
        for name,data in files.items():
            entry=tarfile.TarInfo(name);entry.size=len(data);entry.mode=0o600
            t.addfile(entry,io.BytesIO(data))
    (out/'remote-request.json').write_text(json.dumps(request,indent=2))
    remote='umask 077; mkdir '+shlex.quote(dest)+' && tar -xf - -C '+shlex.quote(dest)
    subprocess.run([*ssh,remote],input=packet.getvalue(),check=True)
    command='tmux -L rua05m new-session -d -s R05M-M01-SAM11 '+shlex.quote('/bin/bash '+dest+'/run.sh')
    subprocess.run([*ssh,command],check=True)
    status=subprocess.check_output([*ssh,'tmux -L rua05m list-panes -t R05M-M01-SAM11 -F '+shlex.quote('#{pane_pid} #{pane_current_command}')],text=True)
    (out/'launch.json').write_text(json.dumps(dict(remote=dest,request=request,status=status,
        submitted=True,terminal_verified=False,independent_tmux=True),indent=2))
    print('registered four-query SAM batch independently launched; terminal/result validation remains separate')


if __name__=='__main__':
    import sys
    main(sys.argv[1])
