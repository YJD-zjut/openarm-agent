"""Read and reconcile the original A10 service. Never submit or dispatch."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import numpy as np


def sha(raw):return hashlib.sha256(raw).hexdigest()


def read(path):return json.loads(path.read_bytes())


def query(host, port, suffix):
    source=('import urllib.request,sys\n'
            f'with urllib.request.urlopen("http://127.0.0.1:{port}{suffix}",timeout=5) as response:\n'
            ' sys.stdout.buffer.write(response.read())\n')
    raw=subprocess.check_output(['ssh','-T','-o','RemoteCommand=none','-o','BatchMode=yes',
                                 '-o','ConnectTimeout=8',host,'python3','-'],input=source.encode())
    return raw,json.loads(raw)


def main(host, original, reuse=None):
    out=Path(os.environ['R04_OUTPUT'])
    root=Path('/data/vla/YJD_rua/experiments-lite')
    fixed=[('vlm','R05M-M03-S21',19040,1300241,1300245),
           ('sam','R05M-M01-SAM07',19042,1300243,1300246)]
    for label,service,port,bridge,worker in fixed:
        raw,health=query(host,port,'/')
        (out/(label+'-health.json')).write_bytes(raw)
        assert health['active']is None and health['alive']is True
        if 'deployment'in health:
            assert health['deployment']['service_id']==service
            assert health['deployment']['worker_pid']==worker
        # The original frozen A10 bridge predates the optional deployment field.
        # Bind its existing records and PIDs rather than hotpatching the service.
        if reuse is None:
            subprocess.run(['rsync','-a','-e','ssh -T -o RemoteCommand=none -o BatchMode=yes',
                            host+':'+str(root/service)+'/',str(out/label)+'/'],check=True)
        else:
            shutil.copytree(reuse/label,out/label)
        assert read(out/label/'service/pid.json')==dict(bridge=bridge,worker=worker)
        assert health['worker']==read(out/label/'service/ready.json')
        script=('import json,pathlib,sys\n'
                f'ids={ [bridge,worker]!r}\n'
                'out={}\n'
                'for pid in ids:\n'
                ' p=pathlib.Path("/proc")/str(pid)\n'
                ' out[pid]=dict(cmdline=p.joinpath("cmdline").read_bytes().decode().split(chr(0)),stat=p.joinpath("stat").read_text())\n'
                'print(json.dumps(out))\n')
        raw=subprocess.check_output(['ssh','-T','-o','RemoteCommand=none','-o','BatchMode=yes',host,'python3','-'],input=script.encode())
        (out/(label+'-processes.json')).write_bytes(raw)
        processes=json.loads(raw)
        assert 'rua_r05m.bridge'in processes[str(bridge)]['cmdline']
        assert str(root/service/'service')in processes[str(bridge)]['cmdline']
        assert any(str(root/service/'code/rua_r05m')in a for a in processes[str(worker)]['cmdline'])
    server=out/'vlm/service'
    replies={}
    wire_names=set()
    rows=[]
    for p in sorted(original.glob('*.request.json'),key=lambda p:(0,int(p.name.split('.')[0]))if p.name.split('.')[0].isdigit()else(1,p.name)):
        if not p.name.split('.')[0].isdigit():continue
        turn=int(p.name.split('.')[0]);q=read(p);client=read(original/f'{turn}.response.json')
        rid=client['client_request_id']
        wire_names.add(rid)
        identity=read(server/(rid+'.identity.json'))
        assert identity['request_id']==rid and identity['run_id']=='R05M-M05-A10'
        assert identity['service_id']=='R05M-M03-S21'and identity['worker_pid']==1300245
        assert read(server/(rid+'.wire.json'))==dict(q,client_request_id=rid)
        response=read(server/(rid+'.response.json'));replies[rid]=response
        assert response['client_request_id']==rid and response['bridge_request_id']==identity['bridge_id']
        progress=read(server/'requests'/rid/'status.json')
        assert progress['identity']==identity and progress['phase']=='completed'and progress['partial']is False
        events=[json.loads(line)for line in (server/'requests'/rid/'events.jsonl').read_bytes().splitlines()]
        assert events and all(e['identity']==identity for e in events)and events[-1]['phase']=='completed'
        u=response['usage'];assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
        token_file=server/'requests'/rid/'tokens.jsonl'
        tokens=[]
        for line in token_file.read_bytes().splitlines():
            e=json.loads(line)
            if 'identity'in e:assert e['identity']==identity
            assert e['start']==len(tokens)and e['partial']is True
            tokens+=e['token_ids']
        assert tokens==response['token_ids']and len(tokens)==u['completion_tokens']
        if client.get('delivery')=='reply_received':
            assert response=={k:v for k,v in client.items()if k!='delivery'}
            disposition='original_client_received'
        else:
            assert turn==44 and rid=='ad611972a7da44e88d23a7cd2063d6f4'
            assert client['error']=='delivery_unknown'and client['delivery']=='unknown'
            disposition='server_complete_client_delivery_unknown_no_dispatch'
        rows.append(dict(turn=turn,request_id=rid,disposition=disposition,usage=u,
                         identity=identity,phase=progress['phase'],completion_wall_ns=progress['wall_ns'],
                         original_client_sha256=sha((original/f'{turn}.response.json').read_bytes()),
                         server_response_sha256=sha((server/(rid+'.response.json')).read_bytes()),
                         token_identity='Original path plus full token/terminal match; old token rows have no embedded identity'))
    assert wire_names=={p.name[:-10]for p in server.glob('*.wire.json')}
    assert len(rows)==45 and sum(r['disposition']=='original_client_received'for r in rows)==44
    last=rows[-1];rid=last['request_id'];raw,status=query(host,19040,'/requests/'+rid)
    assert status['identity']==last['identity']and status['response']==replies[rid]
    (out/'late-status.json').write_bytes(raw)
    semantic=[]
    sam=out/'sam/service'
    for p in sorted(original.glob('semantic-*.request.json')):
        q=read(p);sid=q['client_request_id'];i=read(sam/(sid+'.identity.json'))
        assert i['run_id']==original.name and i['request_id']==sid
        assert i['worker_pid']==1300246 and i['service_id']=='R05M-M01-SAM07'
        assert read(sam/(sid+'.wire.json'))=={k:v for k,v in q.items()if k!='run_id'}
        r=read(sam/(sid+'.response.json'));assert r==read(original/('semantic-'+sid+'.response.json'))
        assert r['source']==q['source']and r['description']==q['description']and r['image_sha256']==q['image_sha256']
        raw_mask=base64.b64decode(r['masks_npz_base64'],validate=True)
        with np.load(io.BytesIO(raw_mask),allow_pickle=False)as packet:masks=packet['masks']
        assert sha(masks.tobytes())==r['mask_array_sha256']
        progress=read(sam/'requests'/sid/'status.json')
        assert progress['identity']==i and progress['phase']=='completed'
        semantic.append(dict(request_id=sid,instances=r['instances'],description=q['description'],
                             inference_s=r['inference_s'],source=q['source']))
    assert {r['request_id']for r in semantic}=={p.name[:-10]for p in sam.glob('*.wire.json')}
    result=dict(reviewer='Monitor',run=original.name,rows=rows,semantic=semantic,
        client_received_tokens=sum(r['usage']['total_tokens']for r in rows[:-1]),
        late_service_tokens=last['usage']['total_tokens'],
        all_service_tokens=sum(r['usage']['total_tokens']for r in rows),
        late_generated_choices=replies[rid]['choices'],model_calls=0,physical_integrations=0,
        client_termination_preserved=read(original/'events.json')['termination'],
        scope='Original A10 service result recovered by GET and immutable records only. Late output never entered old policy or body dispatcher. Client delivery unknown and physical task outcomes unchanged. No request replay, new generation or stop assertion.')
    (out/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('original45 complete server requests;44 originally received;late',result['late_service_tokens'],
          'service total',result['all_service_tokens'],'SAM',len(semantic),'no dispatch')


if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]),None if len(sys.argv)==3 else Path(sys.argv[3]))
