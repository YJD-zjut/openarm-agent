"""Three detached synthetic CPU jobs test signal vs normal terminal bookkeeping."""
import json,os,subprocess,time
from pathlib import Path
from rua_r05m.isolated_job import start

def main(runtime):
 runtime=Path(runtime);out=Path(os.environ['R04_OUTPUT']);rows=[]
 for tag,code,expected in [('M03-JOB27A','raise SystemExit(0)',0),('M03-JOB27B','raise SystemExit(7)',7),('M03-JOB27C','import signal;from pathlib import Path;Path(__import__("os").environ["R04_OUTPUT"],"child-ready").write_text("ready");signal.pause()',143)]:
  start(runtime,tag,['-c',code]);p=runtime/'R05M-jobs'/tag;unit='evorua-R05M-'+tag
  if tag.endswith('C'):
   while not (p/'child-ready').exists():
    status=subprocess.check_output(['systemctl','--user','show',unit,'-p','ActiveState','--value'],text=True).strip();assert status=='active';time.sleep(.05)
   before=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ControlGroup'],text=True);assert '/app.slice/evorua-R05M-'+tag+'.service' in before
   subprocess.run(['systemctl','--user','stop',unit],check=True)
  while not (p/'exit').exists():time.sleep(.05)
  actual=int((p/'exit').read_text().split()[-1]);assert actual==expected
  rows.append(dict(tag=tag,expected=expected,actual=actual,original_request=json.loads((p/'request').read_text()),terminal=(p/'exit').read_text(),unit_after=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState','-p','ExecMainStatus','-p','ExecMainCode'],text=True)))
 (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',jobs=rows,model_calls=0,physical_integrations=0,scope='Actual detached CPU-only success/failure/explicit SIGTERM bookkeeping; no arbitrary task timeout or cancellation policy. New launcher only; old run.sh/exit remain immutable and must use operator-stop/unit/trace to interpret historical conflicting exit0. Does not promise SIGKILL/host crash produces a shell exit record.'),indent=2));print('normal0/error7/explicitTERM143 actual detached terminals differentiated')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
