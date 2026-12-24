"""Reconcile the single A17 failed prefill, then retire only its own idle processes."""
import hashlib,json,os,subprocess
from pathlib import Path

out=Path(os.environ["R04_OUTPUT"])
post=out.parent/"M05-POST17"
read=lambda f: json.loads(f.read_bytes())
audit=read(post/"audit.json")
rid="7de3284aabb945ccb19d73bd85084232"
run="c51614bb3fd84045bcf5a0f5c7ff15b4"
assert (post/"exit").read_text().split()[-1]=="1"
assert "non-normal task terminal" in (post/"log").read_text()
assert audit["run"]==run and audit["events"]=="service_exception"
assert len(audit["requests"])==43 and audit["usage_unknown_requests"]==[rid]
assert all(r["phase"]=="completed" for r in audit["requests"][:-1])
assert audit["requests"][-1]["reason"]=="OutOfMemoryError"
assert read(post/"semantic-audit.json")["semantic_service_wires"]==0
services=read(post/"services.json")
assert services==read(out.parent/"M05-P30/services.json")
assert [r["tag"] for r in services]==["R05M-M03-S31","R05M-M01-SAM15"]
expected=[r["request_id"] for r in audit["requests"]]
assert len(set(expected))==43
ssh=["ssh","-T","-oBatchMode=yes","-oRemoteCommand=none","evorua"]
manifest=(post/"original.sha256").read_bytes()
assert len(manifest.splitlines())==325
subprocess.run(ssh+["cd /data/vla/YJD_rua/experiments-lite/R05M-M05-A17/"+run+" && sha256sum -c --quiet -"],input=manifest,check=True)
(out/"mirror.json").write_text(json.dumps(dict(files=325,sha256=hashlib.sha256(manifest).hexdigest())))
source=(post/"release.py").read_text()
assert hashlib.sha256(source.encode()).hexdigest()=="78bf1de56172b0bd631535504e15f5c81d3eb0234386a8da457993ed568f84cb"
source=source.replace("config=json.loads(sys.stdin.readline());run=json.loads(sys.stdin.readline())",f"config={services!r};run={run!r};expected={expected!r}")
source=source.replace(" for pid,birth in row['birth'].items():assert", """ failed=row['tag']=='R05M-M03-S31'
 assert not (s/'release-A17.json').exists()
 for pid,birth in row['birth'].items():
  if failed and int(pid)==row['pids']['worker']:
   assert not Path('/proc',pid).exists()
   continue
  assert""")
source=source.replace("assert h['alive'] and", "assert h['alive']==(not failed) and")
source=source.replace(" for rid in ids:", """ assert ids==(set(expected) if failed else set())
 if failed:
  err=json.loads((s/(expected[-1]+'.response.json')).read_bytes())
  assert err['reason']=='OutOfMemoryError' and err['service_terminal'] and not err['generation_complete']
 for rid in ids:""")
source=source.replace("status['phase'] in ('completed','failed')","status['phase']==('failed' if rid==expected[-1] else 'completed')")
source=source.replace(" os.kill(row['pids']['bridge'],signal.SIGTERM)",""" pid=row['pids']['bridge']
 assert Path('/proc',str(pid),'stat').read_text().split(') ',1)[1].split()[19]==row['birth'][str(pid)]
 os.kill(pid,signal.SIGTERM)""")
with (out/"release-results.jsonl").open("xb") as f:
    subprocess.run(ssh+["python3 -"],input=source.encode(),stdout=f,check=True)
for n,pid in [(23,"7138"),(24,"7141")]:
    unit=f"evorua-R05M-SSH{n}"
    assert subprocess.check_output(["systemctl","--user","show",unit,"-p","MainPID","--value"],text=True).strip()==pid
    subprocess.run(["systemctl","--user","stop",unit],check=True)
print("325 originals verified, failed worker absent, original idle bridges retired, no replay")
