"""Retire only idle original A10 service pairs whose identities were recovered."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main(host, recovery):
    original=json.loads((recovery/'audit.json').read_bytes())
    assert len(original['rows'])==45 and len(original['semantic'])==1
    out=Path(os.environ['R04_OUTPUT'])
    for label,tag,port,owner in [('vlm','R05M-M03-S21',19040,'R05M-M05-A10'),
                                ('sam','R05M-M01-SAM07',19042,original['run'])]:
        root=recovery/label/'service'
        pids=json.loads((root/'pid.json').read_bytes())
        observed=json.loads((recovery/(label+'-processes.json')).read_bytes())
        start={str(p):observed[str(p)]['stat'].rsplit(') ',1)[1].split()[19]for p in pids.values()}
        payload=dict(tag=tag,port=port,owner=owner,pids=pids,start=start,
                     ready=json.loads((root/'ready.json').read_bytes()))
        script='''import pathlib,json,os,signal,subprocess,time,urllib.request
cfg=json.loads(PAYLOAD)
root=pathlib.Path('/data/vla/YJD_rua/experiments-lite')/cfg['tag']/'service'
assert json.loads((root/'pid.json').read_bytes())==cfg['pids']
for key,pid in cfg['pids'].items():
 p=pathlib.Path('/proc')/str(pid)
 assert p.joinpath('stat').read_text().rsplit(') ',1)[1].split()[19]==cfg['start'][str(pid)]
 cmd=p.joinpath('cmdline').read_bytes().decode().split(chr(0))
 if key=='bridge':assert 'rua_r05m.bridge'in cmd and str(root)in cmd
 else:assert any(str(root.parent/'code/rua_r05m')in a for a in cmd)
with urllib.request.urlopen('http://127.0.0.1:'+str(cfg['port'])+'/',timeout=5)as f:h=json.load(f)
assert h['active']is None and h['alive']and h['worker']==cfg['ready']
wires={p.name[:-10]for p in root.glob('*.wire.json')}
assert wires and wires=={p.name[:-14]for p in root.glob('*.response.json')}
for rid in wires:
 i=json.loads((root/(rid+'.identity.json')).read_bytes())
 assert i['run_id']==cfg['owner']and i['worker_pid']==cfg['pids']['worker']and i['service_id']==cfg['tag']
 s=json.loads((root/'requests'/rid/'status.json').read_bytes())
 assert s['identity']==i and s['phase']=='completed'
record=dict(reason='Original Agent terminal; recovered original replies paired, idle; no request replay',pids=cfg['pids'],requests=len(wires),at_ns=time.time_ns())
target=root/'release-recovery.json';assert not target.exists()
target.write_text(json.dumps(record))
os.kill(cfg['pids']['bridge'],signal.SIGTERM)
for _ in range(100):
 if not any(pathlib.Path('/proc',str(p)).exists()for p in cfg['pids'].values()):break
 time.sleep(.1)
record['still_present']=[p for p in cfg['pids'].values()if pathlib.Path('/proc',str(p)).exists()]
record['gpu']=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used,utilization.gpu','--format=csv'],text=True)
target.write_text(json.dumps(record,indent=2));print(json.dumps(record))
assert not record['still_present']
'''.replace('PAYLOAD',repr(json.dumps(payload)))
        raw=subprocess.check_output(['ssh','-T','-o','RemoteCommand=none','-o','BatchMode=yes',host,'python3','-'],input=script.encode())
        (out/(label+'-release.json')).write_bytes(raw)
        print(label,raw.decode().strip(),flush=True)
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',service_release_only=True,
        vlm=json.loads((out/'vlm-release.json').read_bytes()),sam=json.loads((out/'sam-release.json').read_bytes()),
        model_calls=0,physical_integrations=0,client_unknown_preserved=True),indent=2))


if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]))
