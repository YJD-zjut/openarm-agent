"""Single scheduler, immutable per-episode claims and resumable offline audits."""
import json,os,time,shutil,subprocess as sp,signal,fcntl,hashlib,traceback
from pathlib import Path
from collections import Counter
D=Path(os.environ['D']);P=Path(os.environ['P']);end=int(os.environ['CUTOFF'])
queue=json.load(open('queue.json'))
def write(f,x):
 t=f.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False));t.replace(f)
def read(p):return json.loads(p.read_text())
def seal(j):
 with (j/'SHA256SUMS').open('w') as f:
    for p in sorted(j.rglob('*')):
        if p.is_file() and p.name!='SHA256SUMS':
            f.write(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(j))+'\n')
def finish(j,g,rc):
 spec=read(j/'job.json');k=spec['key']
 row=dict(spec,gpu=g,rc=rc,valid=False)
 try:
    runs=Path(f'g{g}/a21/simulation/runs')
    slot=runs/'QA18f'/k
    run=read(slot/'run.json')['run']
    p=runs/run
    row['run']=run
    if not (j/'raw').exists():shutil.copytree(p,j/'raw')
    e=read(p/'events.json')
    row.update(termination=e['termination'],wall=e.get('wall_s'),requests=len(e['requests']),tokens=sum((v.get('usage') or {}).get('total_tokens',0) for v in e['requests']),calls=[v['tool'] for v in e['calls']])
    assert rc==0
    a,=[json.loads(x[5:]) for x in (j/'audit').read_text().splitlines() if x.startswith('MROW ')]
    assert a['run']==run and a['key']==k and a['trace_sha']==hashlib.sha256((j/'raw/evaluation/trace.jsonl').read_bytes()).hexdigest()
    track=a.pop('track');last=track[-5:]
    held=[n for n in last[-1]['rise'] if len(last)==5 and min(t['rise'][n] for t in last)>=30]
    row.update(a,held=held,target_only=held==[spec['target']+'_1'],other_mm=last[-1]['other_mm'],lift=any(x.get('eligible_lift') for x in a['actions']),placed=any(x.get('placed') for x in a['actions']),valid=True)
 except Exception:
    row['error']=traceback.format_exc()[-700:]
 write(j/'result.json',row);seal(j)
 print(time.strftime('%T'),g,k,row['valid'],row.get('termination'),row.get('placed'),flush=True)
def summarize():
 rows=[read(f) for f in sorted(Path('jobs').glob('*/result.json'))]
 groups={}
 for a in ['A','B','C','base','local','angle']:
    r=[v for v in rows if v['arm']==a];ok=[v for v in r if v['valid']]
    groups[a]=dict(total=len(r),valid=len(ok),**{key:sum(bool(v[key]) for v in ok) for key in ['official','placed','lift','target_only']},tokens=sum(v.get('tokens',0) for v in r),ends=dict(Counter(v.get('termination','unknown') for v in r)))
 write(Path('summary.json'),dict(at=time.time(),groups=groups,running={g:x[0].name for g,x in active.items()},remaining=len(todo)))
 write(Path('results.json'),rows)
def stop(proc):
 try:os.killpg(proc.pid,signal.SIGTERM)
 except ProcessLookupError:return
 try:proc.wait(timeout=8)
 except sp.TimeoutExpired:
    os.killpg(proc.pid,signal.SIGKILL);proc.wait()
def available(g):
 out=sp.check_output(['nvidia-smi','-i',str(g),'--query-gpu=memory.free','--format=csv,noheader,nounits'],timeout=8)
 busy=sp.check_output(['nvidia-smi','-i',str(g),'--query-compute-apps=pid','--format=csv,noheader'],timeout=8)
 return int(out)>29000 and not busy.strip()
active={};todo=[];bad=Counter();pause={}
for s in queue:
 j=Path('jobs')/s['key']
 if not j.exists():todo.append(s)
 elif not (j/'SHA256SUMS').exists():
    if (j/'job.json').exists():
        finish(j,read(j/'job.json')['gpu'],0 if (j/'audit').exists() else -99)
    else:write(j/'result.json',dict(s,valid=False,error='partial claim'));seal(j)
summarize()
try:
 while True:
    now=time.time()
    for g in list(active):
        j,p,start,lock,log=active[g]
        if p.poll() is None and (now-start>900 or now>=end or Path('STOP').exists()):stop(p)
        if p.poll() is None:continue
        log.close();lock.close();del active[g]
        finish(j,g,p.returncode)
        bad[g]=0 if read(j/'result.json')['valid'] else bad[g]+1
        if bad[g]>=2:pause[g]=now+180
        summarize()
    if not active and (not todo or now>end-900 or Path('STOP').exists()):break
    if now<end-900 and todo and not Path('STOP').exists() and not Path('PAUSE').exists() and shutil.disk_usage('.').free>100*1024**3:
        for g in range(4):
            if not todo or g in active or pause.get(g,0)>now:continue
            if bad[g]>=3:continue
            lock=open(P/f'runtime/s9c-gpu{g}.lock','a')
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if not available(g):lock.close();pause[g]=now+30;continue
            except (OSError,sp.SubprocessError,ValueError):lock.close();pause[g]=now+30;continue
            s=todo.pop(0);k=s['key'];j=Path('jobs')/k;j.mkdir()
            write(j/'job.json',dict(s,gpu=g,started=time.time()))
            log=open(j/'log','w')
            p=sp.Popen(['bash',str(D/'night36.sh'),str(Path.cwd()),'job',str(g),k,s['arm']],stdout=log,stderr=sp.STDOUT,start_new_session=True,pass_fds=(lock.fileno(),))
            active[g]=(j,p,time.time(),lock,log)
            print(time.strftime('%T'),'start',g,k,p.pid,flush=True)
            summarize()
    time.sleep(3)
finally:
 for j,p,*_ in active.values():stop(p)
 summarize()
