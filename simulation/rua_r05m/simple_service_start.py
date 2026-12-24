"""Persistently stage two existing-model services for one simple native trial."""
import hashlib,io,json,os,shlex,subprocess,tarfile
from pathlib import Path

def main(vlm='M03-S28',sam='M01-SAM12',mode='original'):
 if mode not in ('original','delta512'):raise ValueError(mode)
 root=Path(__file__).resolve().parents[2];rt=Path(os.environ['OPENARM_SIM_ROOT']);out=Path(os.environ['R04_OUTPUT'])
 ssh=['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=15','evorua']
 source=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip();records=[]
 for old,new,gpu in [('M03-S27',vlm,0),('M01-SAM10',sam,2)]:
  base=rt/'R05M-jobs'/old;req=json.loads((base/'request').read_bytes());files={};inherited={}
  for name in req['files']:
   if not name.endswith('.py'):continue
   # Use current committed implementation, never recover or reuse an old service.
   path=root/'simulation'/name
   if not path.is_file():path=root/'deploy/monitor'/name
   if '/' not in name or not path.is_file():
    path=base/'code'/name
    assert hashlib.sha256(path.read_bytes()).hexdigest()==req['files'][name],name
    inherited[name]=dict(original_deployment=old,sha256=req['files'][name],scope='Unchanged frozen existing worker dependency, not current source.')
   assert path.is_file(),name
   files['code/'+name]=path.read_bytes()
  script=(base/'run.sh').read_text().replace(old,new)
  script=script.replace("trap 'rc=$?;echo", "trap 'rc=$?;echo")
  script=script.replace('test ! -e "$d/start"','test ! -e "$d/start"')
  script=script.replace('exec 9>',"test ! -e \"$d/start\"\ntrap 'exit 143' TERM\ntrap 'exit 130' INT\nexec 9>")
  if gpu==0 and mode=='delta512':
   for name in ('delta_sequence_worker','delta_sequence','hybrid_prefill'):
    rel='rua_r05m/'+name+'.py'
    files['code/'+rel]=(root/'simulation'/rel).read_bytes()
   assert script.count('/rua_r05m/worker.py')==1
   script=script.replace('/rua_r05m/worker.py','/rua_r05m/delta_sequence_worker.py')
  files['run.sh']=script.encode()
  record=dict(id='R05M-'+new,source=source,gpu=gpu,inherited_frozen_dependencies=inherited,purpose='one registered simple OpenArm R05F01 autonomous trial; no task-specific action order',files={k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
  files['request.json']=json.dumps(record,indent=2).encode();packet=io.BytesIO()
  with tarfile.open(fileobj=packet,mode='w') as t:
   for name,raw in files.items():
    e=tarfile.TarInfo(name);e.size=len(raw);e.mode=0o600;t.addfile(e,io.BytesIO(raw))
  dest='/data/vla/YJD_rua/experiments-lite/R05M-'+new
  subprocess.run([*ssh,'umask 077; mkdir '+shlex.quote(dest)+' && tar -xf - -C '+shlex.quote(dest)],input=packet.getvalue(),check=True)
  subprocess.run([*ssh,'tmux -L rua05m new-session -d -s '+record['id']+' '+shlex.quote('/bin/bash '+dest+'/run.sh')],check=True)
  records.append(record)
 (out/'launch.json').write_text(json.dumps(dict(services=records,readiness_verified=False,requests_submitted=0),indent=2));print('new independently hosted services submitted, readiness not yet claimed')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
