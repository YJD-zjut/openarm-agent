"""Two real HTTP bridges/CPU child workers, synthetic only; no model or GPU."""
import json,os
from pathlib import Path
from rua_r05m.bridge_test import BridgeTests

def main():
    first=BridgeTests();second=BridgeTests();first.setUp()
    try:
        second.setUp()
        try:
            a=first.submit('same','hang')[1]['identity'];b=second.submit('same','hang')[1]['identity']
            assert a!=b
            code,wrong=second.call('/cancel',dict(request_id='same',identity=a));assert code==409 and wrong['error']=='cancel_identity_mismatch'
            state=second.call('/requests/same')[1];assert state['worker_alive'] and not any(k in state for k in ['response','failure','cancelled'])
            x=first.call('/cancel',dict(request_id='same',identity=a))[1];y=second.call('/cancel',dict(request_id='same',identity=b))[1]
            assert x['identity']==a and y['identity']==b and x!=y
            assert x['worker_reaped'] and y['worker_reaped']
            assert first.call('/cancel',dict(request_id='same',identity=a))[1]==x
            assert second.call('/cancel',dict(request_id='same',identity=a))[0]==409
            assert second.call('/requests/same')[1]['cancelled']['identity']==b
            out=dict(contributor='Monitor',two_synthetic_services=True,same_request_id=True,wrong_service_identity_rejected_before_signal=True,workers_live_after_wrong_request=True,cancelled=[x,y],idempotent_same_identity=True,model_calls=0,physical_integrations=0,scope='Actual local HTTP/CPU process control only. No school deployment, GPU release, model behavior or historical receipt correction.')
            Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('cross-service stale identity refused; complete cancellation identities retained')
        finally:second.doCleanups()
    finally:first.doCleanups()

if __name__=='__main__':main()
