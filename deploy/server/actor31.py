"""Simulation-only. No ports, no fallbacks, no privileged evaluation data."""
import sys,os,json,subprocess
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from collect18m import cases,task,run
D=Path(__file__).resolve().parent
cmd=sys.argv[1].split('|')+[str(D/'nativeA3.py'),sys.argv[2],sys.argv[3]]
with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as worker:
 try:
    ready=json.loads(worker.stdout.readline())
    assert ready['ready']
    print(ready,flush=True)
    def model(d):
        worker.stdin.write(json.dumps(d)+'\n');worker.stdin.flush()
        out=json.loads(worker.stdout.readline())
        print('native',out.get('images'),out.get('usage'),out.get('error'),flush=True)
        return out
    probes=[]
    for k in sys.argv[4:]:
        assert k[0] in 'PJ' and 72<=int(k[1:])<=75
        cases[k]=(2000+int(k[1:]),cases[k[0]][1],0)
        assert not Path('runs/QA18f',k).exists()
        p=run(k,model=model,effort='none',limit=512,experiment=task('QA',k))
        ev=json.loads((p/'events.json').read_text())
        print(k,ev['termination'],ev.get('exception'),flush=True)
        if ev['termination'] in ('exception','api_error'):raise RuntimeError('quarantine')
        if os.environ.get('A31_REPLAY')=='1':
            for i in range(min(2,len(ev['requests']))):
                probes.append((p,i))
    # Only after the closed loop. Never pass replay results to the agent.
    for p,i in probes:
        data=json.loads((p/f'{i}.request.json').read_text())
        out=model(data)
        (p/f'{i}.replay.json').write_text(json.dumps(out))
 finally:
    worker.stdin.close()
    if worker.wait(timeout=60):raise RuntimeError('worker failed')
