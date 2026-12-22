"""Run the frozen worker with request observation around its existing generate call."""
import importlib.util,os,sys,json,time,faulthandler,signal
from pathlib import Path
from rua_r05m.progress import RequestProgress,ObserveAndCancel
spec=importlib.util.spec_from_file_location('frozen_worker',os.environ['R05_FROZEN_WORKER'])
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
faulthandler.register(signal.SIGUSR1,file=sys.stderr,all_threads=True)
original=base.turn

def turn(request,i,native,proc,net,device,dtype,stops,cap):
    request=dict(request)
    identity=request.pop('_monitor')
    assert identity['request_id']==request['client_request_id'] and identity['worker_pid']==os.getpid()
    journal=RequestProgress(os.environ['R05_PROGRESS_ROOT'],identity)
    class Net:
        def __getattr__(self,k):return getattr(net,k)
        def generate(self,**kw):
            length=int(kw['input_ids'].shape[-1])
            journal.record('inputs_prepared',prompt_tokens=length)
            journal.prepared(length)
            criteria=list(kw.get('stopping_criteria') or [])
            criteria.append(ObserveAndCancel(journal))
            kw['stopping_criteria']=criteria
            # Optional diagnostic only. Preserve the frozen model call and every
            # original exception; do not turn memory sampling into a budget.
            resource_observation=os.environ.get('R05_RESOURCE_OBSERVATION')=='1'
            if resource_observation:
                import torch
                from rua_r05m.resources import record_resources
                record_resources(journal,'before_generate',torch.cuda,device)
            try:
                out=net.generate(**kw)
            except BaseException:
                if resource_observation:
                    record_resources(journal,'generate_exception',torch.cuda,device)
                raise
            if resource_observation:
                record_resources(journal,'after_generate',torch.cuda,device)
            journal.generated(out[0,length:].tolist())
            return out
    try:
        result=original(request,i,native,proc,Net(),device,dtype,stops,cap)
        if journal.cancelled():
            journal.finish('cancelled',resource_released=False)
            return dict(error='operator_cancelled',generation_complete=False,partial=True,client_request_id=identity['request_id'])
        journal.finish('failed' if result.get('error') else 'completed',partial=bool(result.get('error')))
        return result
    except BaseException as exc:
        journal.finish('failed',error=type(exc).__name__,partial=True)
        raise
base.turn=turn
if __name__=='__main__':base.main(Path(sys.argv[1]),sys.argv[2])
