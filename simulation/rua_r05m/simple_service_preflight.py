"""Out-of-band readiness, exact staged files and process-birth identity."""
import json,os,subprocess,re
from pathlib import Path

def main(vlm='M03-S28',sam='M01-SAM12'):
 if not (re.fullmatch(r'M03-S[0-9]+',vlm) and re.fullmatch(r'M01-SAM[0-9]+',sam)):
  raise ValueError('explicit registered deployment identities required')
 script='''import json,hashlib,urllib.request
from pathlib import Path
rows=[]
for name,port in [('M03-S28',19040),('M01-SAM12',19042)]:
 p=Path('/data/vla/YJD_rua/experiments-lite/R05M-'+name);r=json.loads((p/'request.json').read_text())
 for name,sha in r['files'].items():assert hashlib.sha256((p/name).read_bytes()).hexdigest()==sha
 h=json.load(urllib.request.urlopen('http://127.0.0.1:'+str(port)+'/',timeout=5))
 assert h['alive'] and h['active'] is None and h['worker']['ready']
 assert h['deployment']['service_id']==r['id'] and h['deployment']['gpu']==str(r['gpu'])
 ids=json.loads((p/'service/pid.json').read_text());birth={str(pid):(Path('/proc')/str(pid)/'stat').read_text().rsplit(') ',1)[1].split()[19] for pid in ids.values()}
 assert h['deployment']['worker_pid']==ids['worker']
 assert not list((p/'service').glob('*.wire.json'))
 rows.append(dict(tag=r['id'],port=port,pids=ids,birth=birth,worker=h['worker'],deployment=h['deployment'],source_request=r))
print(json.dumps(rows))
'''
 script=script.replace('M03-S28',vlm).replace('M01-SAM12',sam)
 raw=subprocess.check_output(['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=15','evorua','python3 -'],input=script.encode());rows=json.loads(raw)
 out=Path(os.environ['R04_OUTPUT']);(out/'services.json').write_bytes(raw)
 assert rows[0]['worker']['profile']=='openarm-g-native' and rows[0]['worker']['capacity']==262144
 assert rows[0]['worker']['argument_feedback'] and not rows[0]['worker']['thinking_mode']
 (out/'deployment.json').write_text(json.dumps(rows[0]['deployment'],indent=2))
 (out/'audit.json').write_text(json.dumps(dict(services=rows,requests=0,source_files_and_pid_birth_verified=True,scope='Actual idle readiness and zero prior wires, not model task/physical success or arbitrary long-context guarantee.'),indent=2));print('both exact fresh services ready, idle, zero requests and PID birth recorded')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
