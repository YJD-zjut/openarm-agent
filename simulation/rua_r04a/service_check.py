"""Reconcile per-client artifacts with each independently archived bridge."""
import hashlib
import json
import os
from pathlib import Path

root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-jobs'
out={}
for gpu in range(4):
    server=root/f'R04M-SVC10G{gpu}/server'
    matched=set()
    for batch in (['04','06'] if gpu!=3 else ['04']):
        tag=f'R04M-RA{batch}G{gpu}'
        client=root/tag
        rows=json.loads((client/'summary.json').read_bytes())
        for n,row in enumerate(rows):
            raw=(client/f'{n}.wire').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==row['request']
            wire=json.loads(raw)
            reply=json.loads((client/f'{n}.response').read_bytes())
            key=reply['bridge_request_id']
            assert key not in matched
            matched.add(key)
            assert json.loads((server/(key+'.wire')).read_bytes())==dict(wire,client_request_id=reply['client_request_id'])
            assert reply.pop('delivery')=='reply_received'
            assert json.loads((server/(key+'.response')).read_bytes())==reply
            assert reply['thinking_mode']==(gpu>=2)
            if reply.get('error'):
                assert reply['error']=='service_exception' and reply['service_terminal']
                assert reply['resource_failure']=='out_of_memory' and 'OutOfMemoryError' in (server/'log').read_text()
                assert 'usage' not in reply and 'choices' not in reply
            else:
                assert reply['images']==row['n']==reply['template'].count('<|image_pad|>')
            print(tag,n,row.get('reply','')[:14],row['resource_failure'],row['usage'])
        if batch=='04':
            print('identical tokens',rows[0]['tokens_sha256']==rows[-1]['tokens_sha256'])
        out[tag]=rows
    assert matched=={x.stem for x in server.glob('*.wire')}=={x.stem for x in server.glob('*.response')}
(Path(os.environ['R04_OUTPUT'])/'summary.json').write_text(json.dumps(out,indent=2))
