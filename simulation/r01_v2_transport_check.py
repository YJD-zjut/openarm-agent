"""Offline regression: real trial default sender, no server or physical worker."""
import http.client
import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import r01_v2_agent as agent


def main(folder):
    raw = (folder/'1.wire').read_bytes()
    assert agent.sha(raw) == '439376a8dfc91af98ec849858412fda47f08bd23d1ec89277cf90952ced150d7'
    wire = json.loads(raw)
    parts = wire['messages'][0]['content'][1:]
    journal, = folder.glob('1e9fc*.jsonl')
    pre, = [r for r in map(json.loads, journal.read_text().splitlines()) if r['kind']=='preflight']
    n = pre['expected']
    assert pre['wire']==agent.sha(raw)
    for case in ('success','timeout','drift'):
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent,'optical',return_value=parts), \
                patch.object(agent,'count',return_value=n), patch.object(http.client,'HTTPConnection') as factory:
            session = Mock(arm=SimpleNamespace(run=Path(tmp)))
            conn = factory.return_value
            reply = conn.getresponse.return_value
            reply.status = 200
            if case=='timeout':
                conn.getresponse.side_effect = TimeoutError('synthetic timeout')
            k = n + int(case=='drift')
            data = dict(model='qwen4',usage=dict(prompt_tokens=k,completion_tokens=1,total_tokens=k+1),
                        choices=[dict(finish_reason='stop',message=dict(role='assistant',content='UNKNOWN'))])
            reply.read.return_value = json.dumps(data).encode()
            try:
                answer = agent.trial(session,'review',time.monotonic()+600)
            except TimeoutError as e:
                assert case=='timeout' and str(e)=='synthetic timeout'
            except ValueError as e:
                assert case=='drift' and str(e)=='token_count_drift'
            else:
                assert case=='success' and answer=='UNKNOWN'
            factory.assert_called_once_with('127.0.0.1',11439,timeout=75)
            conn.request.assert_called_once_with('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
            conn.getresponse.assert_called_once_with()
            conn.close.assert_called_once_with()
            assert (Path(tmp)/'1.wire').read_bytes()==raw
            saved = Path(tmp)/'1.response'
            if case=='timeout':
                assert not saved.exists()
                session.delivery.assert_not_called()
            else:
                assert saved.read_bytes()==reply.read.return_value
                session.delivery.assert_called_once_with(wire,data)
            for event in ('charge','answer'):
                assert sum(c.args[0]==event for c in session.event.call_args_list)==int(case=='success')
            print('PASS synthetic',case,agent.sha(raw),n)


if __name__=='__main__':
    import sys
    main(Path(sys.argv[1]))
