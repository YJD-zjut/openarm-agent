"""One detached, isolated original-wire diagnostic per registered arm. No dispatcher."""
import hashlib,json,os,signal,subprocess,sys,time,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parent
s=root/'service'
read=lambda p:json.loads(p.read_bytes())
cfg=read(root/'request.json')
def rpc(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:'+str(cfg['port'])+path,
        data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=20) as r:return json.load(r)
def birth(pid):return Path('/proc',str(pid),'stat').read_text().rsplit(') ',1)[1].split()[19]
while not (s/'ready.json').exists():
    assert not (root/'exit').exists()
    time.sleep(1)
time.sleep(1)
pids=read(s/'pid.json')
born={k:birth(v) for k,v in pids.items()}
h=rpc('/')
assert h['deployment']['service_id']==cfg['id'] and h['alive'] and not h['active']
assert h['worker']['revision']=='851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a'
assert h['deployment']['worker_pid']==pids['worker']
(root/'birth.json').write_text(json.dumps(dict(pids=pids,birth=born,health=h)))
guard=subprocess.Popen([sys.executable,'-m','rua_r05m.guard','--output',str(root/'guard'),'--port',str(cfg['port']),'--service-pid',str(pids['bridge'])])
rows=[]
for n,source in cfg['wires'].items():
    raw=(root.parent/'R05M-M03-S31/service'/(source['id']+'.wire.json')).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==source['wire_sha']
    q=json.loads(raw)
    rid=cfg['id']+'-turn'+n
    q.update(client_request_id=rid,run_id=cfg['id'])
    identity=rpc('/submit',q)['identity']
    assert identity==dict(h['deployment'],run_id=cfg['id'],request_id=rid,bridge_id=identity['bridge_id'])
    print('accepted',identity,flush=True)
    while True:
        status=rpc('/requests/'+rid)
        if any(k in status for k in ('response','cancelled','failure')):break
        time.sleep(1)
    r=status['response']
    assert r['bridge_request_id']==identity['bridge_id'] and r['client_request_id']==rid
    assert read(s/(rid+'.response.json'))==r
    phase=read(s/'requests'/rid/'status.json')
    assert phase['identity']==identity and phase['phase'] in ('completed','failed')
    rows.append(dict(turn=n,identity=identity,phase=phase['phase'],usage=r.get('usage'),error=r.get('reason'),peak=r.get('peak_bytes')))
    (root/'results.json').write_text(json.dumps(rows,indent=2))
    print(rows[-1],flush=True)
    if r.get('error'):break
h=rpc('/')
assert h['active'] is None and h['deployment']['service_id']==cfg['id']
assert {f.name[:-10] for f in s.glob('*.wire.json')}=={r['identity']['request_id'] for r in rows}
assert read(s/'pid.json')==pids
for k,v in pids.items():
    if k=='worker' and not Path('/proc',str(v)).exists():
        assert rows[-1]['phase']=='failed'
    else:assert birth(v)==born[k]
cmd=Path('/proc',str(pids['bridge']),'cmdline').read_bytes().split(b'\0')
assert b'rua_r05m.bridge' in cmd and str(s).encode() in cmd
os.kill(pids['bridge'],signal.SIGTERM)
guard.wait()
assert all(not Path('/proc',str(v)).exists() for v in pids.values())
(root/'release.json').write_text(json.dumps(dict(pids=pids,absent=True,at=time.time_ns())))
