"""Wait on the actual unit, then evaluate copied original evidence, never the live world."""
import hashlib,json,os,shutil,subprocess,tempfile,time
from pathlib import Path
from evaluate import evaluate

def main(root,unit='evorua-R05M-M05-A15'):
 root=Path(root);out=Path(os.environ['R04_OUTPUT'])
 if unit not in ('evorua-R05M-M05-A15','evorua-R05M-M05-A16','evorua-R05M-M05-A17','evorua-R05M-M05-A18'):raise ValueError('registered trial only')
 while subprocess.run(['systemctl','--user','is-active','--quiet',unit]).returncode==0:
  time.sleep(2)
 assert (root/'events.json').is_file(),'no original terminal event file; do not infer outcome'
 ev=json.loads((root/'events.json').read_bytes());ops=json.loads((root/'operations.json').read_bytes())
 numeric=sorted((p for p in root.glob('*.response.json') if p.name.split('.')[0].isdigit()),key=lambda f:int(f.name.split('.')[0]))
 costs=[]
 for f in numeric:
  r=json.loads(f.read_bytes());costs.append(dict(turn=int(f.name.split('.')[0]),usage=r.get('usage'),delivery=r.get('delivery'),error=r.get('error')))
 required=['physics.npz','contacts.json','config.json','layout.json','operations.json','stages.json']
 before={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in required if (root/n).exists()}
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/root.name;p.mkdir()
  for n in before:shutil.copyfile(root/n,p/n)
  for f in numeric:shutil.copyfile(f,p/f.name)
  physical=evaluate(p)
 assert before=={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in before}
 assert len(physical['objects'])==1 and physical['objects'][0]['block']=='block0' and physical['objects'][0]['color']=='blue'
 calls=[dict(turn=c['i'],tool=c['tool'],result=c['result']) for c in ev['calls']]
 frozen=subprocess.check_output(['git','-C',str(root.parents[2]),'rev-parse','HEAD'],text=True).strip()
 result=dict(contributor='Monitor',run=root.name,frozen_source=frozen,actual_termination=ev['termination'],exception=ev.get('exception'),actual_agent_sim_s=ev['sim_s'],model_responses=len(numeric),known_total_tokens=sum((c['usage'] or {}).get('total_tokens',0) for c in costs),usage_unknown=[c['turn'] for c in costs if c['usage'] is None],costs=costs,operations=ops,calls=calls,physical=physical,original_required_sha256=before,original_evaluation_inputs_unchanged=True,model_calls=0,physical_integrations=0,scope='Existing evaluate.py run only on copied original artifacts. Per-object blue held/temporal evidence, not legacy red_lift_hold/other_disturbance wrappers; numeric strict metrics retained. Partial operations and exact software status distinct from unknown or physical stop. Original callback failure retained, no replay/score overwrite/learning qualification. Postdecision passive hold may contribute final physics and must be separated using events sim_s/window timestamps. Independent Scientist review remains required.')
 (out/'audit.json').write_text(json.dumps(result,indent=2));print('terminal original per-object effects/costs/partial operations preserved without modifying original evaluator inputs')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
