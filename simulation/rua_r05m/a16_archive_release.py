"""Copy reconciled immutable originals, then release only original idle services."""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path

def main(original,recovery,post):
 original,recovery,post=map(Path,(original,recovery,post));out=Path(os.environ['R04_OUTPUT'])
 while subprocess.run(['systemctl','--user','is-active','--quiet','evorua-R05M-M05-REC17']).returncode==0:time.sleep(2)
 audit=json.loads((recovery/'audit.json').read_bytes())
 assert audit['original_tree_unchanged'] and len(audit['rows'])==118
 assert audit['original_termination']=='delivery_unknown' and audit['semantic_requests']==0
 def manifest():return {str(p.relative_to(original)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(original.rglob('*'))if p.is_file()}
 before=manifest();expected={s[66:].removeprefix('./'):s[:64]for s in (post/'original.sha256').read_text().splitlines()}
 assert before==expected
 (out/'original.sha256').write_text(''.join(h+'  '+n+'\n'for n,h in before.items()))
 ssh=['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=8']
 remote='/data/vla/YJD_rua/experiments-lite/R05M-M05-A16/'+original.name
 subprocess.run([*ssh,'evorua','mkdir','-p',remote],check=True)
 subprocess.run(['rsync','-a','-e',' '.join(ssh),str(original)+'/',str(out/'original.sha256'),'evorua:'+remote+'/'],check=True)
 script='''from pathlib import Path
import hashlib,json
root=Path(REMOTE)
expected={s[66:]:s[:64]for s in (root/'original.sha256').read_text().splitlines()}
actual={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*')if p.is_file()and p.name!='original.sha256'}
assert actual==expected
print(json.dumps(dict(files=len(actual),bytes=sum((root/n).stat().st_size for n in actual),every_original_sha_verified=True,root=str(root))))
'''.replace('REMOTE',repr(remote))
 raw=subprocess.check_output([*ssh,'evorua','python3','-'],input=script.encode());(out/'second-copy.json').write_bytes(raw);second=json.loads(raw)
 assert second['files']==len(before)
 frozen=json.loads((post/'request').read_bytes());release=(post/'release.py').read_bytes()
 assert hashlib.sha256(release).hexdigest()==frozen['files']['release.py']
 config_raw=(post/'services.json').read_bytes();assert hashlib.sha256(config_raw).hexdigest()==frozen['files']['services.json']
 config=json.loads(config_raw)
 source=release.decode().replace('config=json.loads(sys.stdin.readline());run=json.loads(sys.stdin.readline())','config='+repr(config)+';run='+repr(original.name))
 assert source!=release.decode()
 source=source.replace('release-A16.json','release-REC17.json')
 raw=subprocess.check_output([*ssh,'evorua','python3','-'],input=source.encode());(out/'release-results.jsonl').write_bytes(raw)
 released=[json.loads(s)for s in raw.splitlines()];assert len(released)==2 and all(not r['still_present']for r in released)
 for row in config:
  path='/data/vla/YJD_rua/experiments-lite/'+row['tag']+'/service/release-REC17.json'
  subprocess.run(['rsync','-a','-e',' '.join(ssh),'evorua:'+path,str(out/(row['tag']+'-release.json'))],check=True)
 assert before==manifest()
 result=dict(contributor='Monitor',run=original.name,second_copy=second,released=released,original_tree_unchanged=True,original_client_termination='delivery_unknown',client_received_tokens=audit['original_client_received_tokens'],late_service_only_tokens=audit['late_service_only_tokens'],actual_service_total_tokens=audit['actual_service_total_tokens'],model_calls=0,physics_steps=0,scope='Exact original second copy and existing frozen strict release after all118 records, idle and PID birth checks. Only own S30/SAM14 original bridge/worker pairs stopped; no restart, request replay or late proposal dispatch. Client delivery_unknown and task outcome unchanged.')
 (out/'audit.json').write_text(json.dumps(result,indent=2));print('original second-copy verified; exact own idle services released, no replay')

if __name__=='__main__':main(*sys.argv[1:])
