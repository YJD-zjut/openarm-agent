"""One owned real-model lifecycle probe; event-triggered diagnostic cancellation only."""
import hashlib,json,os,signal,subprocess,sys,time,urllib.request,urllib.error
from pathlib import Path

def main(root):
    root=Path(root).resolve();record=json.loads((root/'request.json').read_text());port=record['port'];code=root/'code';owned=None
    def save(n,x):(root/n).write_text(json.dumps(x,indent=2,allow_nan=False))
    def event(**x):
        with (root/'events.jsonl').open('a') as f:f.write(json.dumps(dict(wall_ns=time.time_ns(),**x))+'\n')
    def birth(pid):
        try:return Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()[19]
        except FileNotFoundError:return None
    def call(path,data=None):
        request=urllib.request.Request('http://127.0.0.1:'+str(port)+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=10) as r:return r.status,json.load(r)
        except urllib.error.HTTPError as e:return e.code,json.load(e)
    for f,sha in record['files'].items():assert hashlib.sha256((code/f).read_bytes()).hexdigest()==sha
    env=dict(os.environ,R05_PROGRESS_ROOT=str(root/'service/requests'),R05_FROZEN_WORKER=str(code/'open_worker.py'),PYTHONPATH=str(code)+':/data/vla/YJD_rua/tmp')
    args=[sys.executable,'-m','rua_r05m.bridge','--worker',str(code/'rua_r05m/worker.py'),'--model','/data/vla/YJD_rua/models/Qwen3.5-4B','--output',str(root/'service'),'--service',record['id'],'--gpu',str(record['gpu']),'--port',str(port)]
    log=(root/'service.log').open('a');proc=subprocess.Popen(args,cwd=code,env=env,stdout=log,stderr=log,start_new_session=True);proc_birth=birth(proc.pid)
    save('started.json',dict(bridge_pid=proc.pid,bridge_birth=proc_birth,argv=args))
    try:
        while not (root/'service/ready.json').exists():
            if proc.poll() is not None:raise RuntimeError('owned service ended before ready')
            event(loading=True,pid=proc.pid,birth=proc_birth);time.sleep(1)
        while True:
            try:status,health=call('/');break
            except urllib.error.URLError:
                if proc.poll() is not None:raise
                time.sleep(.1)
        assert status==200 and health['active'] is None and health['alive']
        assert health['deployment']['service_id']==record['id'] and health['deployment']['gpu']==str(record['gpu'])
        worker=health['deployment']['worker_pid'];owned=dict(bridge_pid=proc.pid,bridge_birth=proc_birth,worker_pid=worker,worker_birth=birth(worker));save('identity.json',owned);save('ready.json',health)
        assert not list((root/'service').glob('*.wire.json'))
        request=dict(profile='openarm-g-native',model='qwen4',client_request_id='R05M-M03-C26-REQUEST',run_id='R05M-M03-C26',messages=[dict(role='user',content='Write the consecutive positive integers starting at 1, one per line. Continue the sequence without commentary.')],tools=[],temperature=0,reasoning_effort='low')
        save('submitted-request.json',request);status,accepted=call('/submit',request);assert status==202;save('accepted.json',accepted);ident=accepted['identity'];rid=ident['request_id']
        assert ident['worker_pid']==worker and ident['service_id']==record['id']
        # This wait observes actual generation. There is no output/time/round cutoff.
        while True:
            status,state=call('/requests/'+rid);assert status==200 and state['identity']==ident
            event(state=state)
            if any(k in state for k in ('response','failure','cancelled')):raise RuntimeError('request terminal before diagnostic cancellation; not retried')
            if (state['progress'].get('generated_tokens') or 0)>0:break
            time.sleep(.1)
        wrong=dict(ident,service_id='R05M-M03-S25');status,reject=call('/cancel',dict(request_id=rid,identity=wrong));assert status==409 and reject['error']=='cancel_identity_mismatch';save('wrong-identity.json',reject)
        status,still=call('/requests/'+rid);assert status==200 and still['worker_alive'] and birth(worker)==owned['worker_birth'] and not any(k in still for k in ('cancelled','failure','response'));save('after-wrong.json',still)
        status,diag=call('/diagnose',dict(request_id=rid));assert status==200 and diag['identity']==ident and diag['stack_requested'];save('diagnostic.json',diag)
        status,cancel=call('/cancel',dict(request_id=rid,identity=ident));assert status==200 and cancel['identity']==ident and cancel['worker_reaped'] and cancel['generation_complete'] is False and cancel['physical_stop'] is None;save('cancelled.json',cancel)
        status,terminal=call('/requests/'+rid);assert status==200 and terminal['cancelled']==cancel and not terminal['worker_alive'];save('terminal.json',terminal)
        status,idem=call('/cancel',dict(request_id=rid,identity=ident));assert status==200 and idem==cancel
        status,wrong_after=call('/cancel',dict(request_id=rid,identity=wrong));assert status==409
        status,health=call('/');assert status==200 and not health['alive'] and health['active'] is None
        assert birth(worker)!=owned['worker_birth']
        inventory=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader'],text=True);assert str(worker) not in [line.split(',')[0].strip() for line in inventory.splitlines()]
        out=dict(contributor='Monitor',source=record['source'],service=record['id'],identity=ident,cancel=cancel,wrong_identity_refused_before_signal=True,real_decode_before_cancel=True,generated_tokens_before_wrong=state['progress']['generated_tokens'],actual_request_count=len(list((root/'service').glob('*.wire.json'))),terminal_worker_absent=True,owned_gpu_process_absent=True,gpu_inventory_after=inventory,model_requests=1,usage=None,physical_integrations=0,scope='Real existing ordinary 4B decode, exact-identity cancellation, idempotence and owned worker GPU release only. Diagnostic deliberately interrupted after real progress; no default generation cutoff, useful answer, task success, global server GPU freedom or physical stop claim. Request-id-only compatibility remains.')
        assert out['actual_request_count']==1;save('audit.json',out);event(probe_passed=True)
    finally:
        # Dedicated bridge finalizer owns only its child; no other service is signalled.
        if proc.poll() is None and birth(proc.pid)==proc_birth:
            os.kill(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                event(bridge_exit_unconfirmed=True,pid=proc.pid);raise
        save('cleanup.json',dict(bridge_exit=proc.poll(),bridge_birth_now=birth(proc.pid),worker_birth_now=None if owned is None else birth(owned['worker_pid']),expected=owned))
        log.close()

if __name__=='__main__':
    main(sys.argv[1])
