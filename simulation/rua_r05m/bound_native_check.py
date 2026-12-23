"""Actual existing native worker through BoundService, with a pre-submit mismatch."""
import json
import os
from pathlib import Path
import sys
from rua_r05m.views_trial import build_client
from rua_r05m.session_binding import BoundService
from deploy.monitor.open_worker import PROFILE


def main(port, deployment):
    output=Path(os.environ['R04_OUTPUT'])
    endpoint=json.loads(deployment.read_bytes())
    wire=dict(profile=PROFILE,model='qwen4',messages=[dict(role='user',content='Reply exactly READY.')],
              tools=[],temperature=0,reasoning_effort='low')
    bad=BoundService(262144,port=port,timeout=10,thinking=False,run_id='R05M-M03-P08-BAD',
                     endpoint=dict(endpoint,gpu='3'),journal=output/'wrong-site')
    rejected=bad(wire)
    assert rejected['error']=='configuration_error'and rejected['delivery']=='not_sent'
    assert not bad.blocked and not list((output/'wrong-site').glob('*.jsonl'))
    good=build_client('R05M-M03-P08',port,deployment,output/'requests')
    reply=good(wire)
    (output/'actual-response.json').write_text(json.dumps(reply,indent=2))
    assert not reply.get('error')and reply['delivery']=='reply_received'and not good.blocked
    assert reply['choices'][0]['message']['content'].strip()=='READY'
    request_id=reply['client_request_id']
    status=good.once('GET','/requests/'+request_id)
    assert status[0]==200 and status[1]['response']=={k:v for k,v in reply.items()if k!='delivery'}
    records=[json.loads(l)for l in (output/'requests'/(request_id+'.jsonl')).read_bytes().splitlines()]
    assert records[0]['event']=='post_intent'and records[1]['event']=='accepted'
    assert records[-1]['event']=='transport_response'
    assert all(r['request_id']==request_id for r in records)
    assert records[1]['identity']==status[1]['identity']
    assert good.latest_progress['phase']=='completed'and good.latest_progress['partial']is False
    result=dict(contributor='Monitor',service_id=endpoint['service_id'],endpoint=endpoint,
        wrong_site=rejected,wrong_site_requests_submitted=0,actual_response=reply,
        queried_status=status[1],journal_events=[r['event']for r in records],
        native_validation='Completed in inherited Native.__call__, actual response archived separately from pre-validation transport journal',
        model_requests=1,physical_integrations=0,action_dispatches=0,
        scope='Real native ordinary 4B short diagnostic only. No max-token override, physical body or tool dispatch. Does not repeat all historical cancellation tests or prove task behavior, thinking mode or long-context memory use.')
    (output/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('actual BoundService READY and wrong-site no-submit passed;usage',reply['usage'])


if __name__=='__main__':main(int(sys.argv[1]),Path(sys.argv[2]))
