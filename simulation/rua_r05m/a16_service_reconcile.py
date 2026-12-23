"""Read original A16 service records after connectivity restoration; never infer."""
import json
import os
from pathlib import Path
import subprocess
import sys

from rua_r05m.late_service_recovery import query, read, sha


def main(original, config_file):
    original=Path(original);out=Path(os.environ['R04_OUTPUT'])
    config=read(Path(config_file));host='evorua'
    assert original.name=='4c51a835d1ab49c98b7a7f71f49f4da4'
    before={str(p.relative_to(original)):sha(p.read_bytes())for p in original.rglob('*')if p.is_file()}
    remote=Path('/data/vla/YJD_rua/experiments-lite')
    ssh=['ssh','-T','-o','BatchMode=yes','-o','RemoteCommand=none','-o','ConnectTimeout=8']
    for label,row in zip(('vlm','sam'),config):
        raw,health=query(host,row['port'],'/');(out/(label+'-health.json')).write_bytes(raw)
        assert health['alive'] and health['active'] is None
        assert health['deployment']==row['deployment'] and health['worker']==row['worker']
        script='''from pathlib import Path
import json
config=CONFIG
root=Path('/data/vla/YJD_rua/experiments-lite')/config['tag']/'service'
assert json.loads((root/'pid.json').read_text())==config['pids']
result={}
for pid,birth in config['birth'].items():
 p=Path('/proc')/pid
 stat=p.joinpath('stat').read_text();assert stat.split(') ',1)[1].split()[19]==birth
 cmd=p.joinpath('cmdline').read_bytes().decode().split(chr(0))
 result[pid]=dict(stat=stat,cmdline=cmd)
assert 'rua_r05m.bridge' in result[str(config['pids']['bridge'])]['cmdline']
assert str(root) in result[str(config['pids']['bridge'])]['cmdline']
print(json.dumps(result))
'''.replace('CONFIG',repr(row))
        raw=subprocess.check_output([*ssh,host,'python3','-'],input=script.encode())
        (out/(label+'-processes.json')).write_bytes(raw)
        (out/label/'service').mkdir(parents=True,exist_ok=False)
        subprocess.run(['rsync','-a','-e',' '.join(ssh),host+':'+str(remote/row['tag']/'service')+'/',
                        str(out/label/'service')+'/'],check=True)
    server=out/'vlm/service';rows=[];request_ids=set()
    files=sorted(original.glob('*.request.json'),key=lambda p:int(p.name.split('.')[0])if p.name.split('.')[0].isdigit()else 10**9)
    for file in files:
        if not file.name.split('.')[0].isdigit():continue
        turn=int(file.name.split('.')[0]);request=read(file);client=read(original/f'{turn}.response.json')
        rid=client['client_request_id'];assert rid not in request_ids;request_ids.add(rid)
        ident=read(server/(rid+'.identity.json'));reply=read(server/(rid+'.response.json'))
        status=read(server/'requests'/rid/'status.json')
        assert ident['request_id']==rid and ident['run_id']=='R05M-M05-A16'
        assert ident['service_id']==config[0]['tag'] and ident['worker_pid']==config[0]['pids']['worker']
        assert read(server/(rid+'.wire.json'))==dict(request,client_request_id=rid)
        assert reply['client_request_id']==rid and reply['bridge_request_id']==ident['bridge_id']
        assert status['identity']==ident and status['phase']=='completed' and status['partial'] is False
        events=[json.loads(s)for s in (server/'requests'/rid/'events.jsonl').read_text().splitlines()]
        assert events[-1]['phase']=='completed' and all(e['identity']==ident for e in events)
        tokens=[]
        for s in (server/'requests'/rid/'tokens.jsonl').read_text().splitlines():
            event=json.loads(s)
            if 'identity'in event:assert event['identity']==ident
            assert event['start']==len(tokens) and event['partial'] is True
            tokens.extend(event['token_ids'])
        usage=reply['usage'];assert tokens==reply['token_ids']
        assert len(tokens)==usage['completion_tokens'] and usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens']
        if client.get('delivery')=='reply_received':
            assert reply=={k:v for k,v in client.items()if k!='delivery'}
            disposition='original_client_received'
        else:
            assert turn==117 and rid=='5effd74016ee4d34ac7ba1e3b3420bc0'
            assert client['delivery']=='unknown' and client['error']=='delivery_unknown'
            disposition='server_completed_but_never_delivered_or_dispatched'
        rows.append(dict(turn=turn,request_id=rid,identity=ident,usage=usage,disposition=disposition,
                         original_client_sha256=sha((original/f'{turn}.response.json').read_bytes()),
                         server_response_sha256=sha((server/(rid+'.response.json')).read_bytes())))
    assert len(rows)==118 and request_ids=={p.name[:-10]for p in server.glob('*.wire.json')}
    assert sum(r['disposition']=='original_client_received'for r in rows)==117
    assert not list((out/'sam/service').glob('*.wire.json')) and not list(original.glob('semantic-*.request.json'))
    raw,late=query(host,config[0]['port'],'/requests/'+rows[-1]['request_id'])
    assert late['identity']==rows[-1]['identity'] and late['response']==read(server/(rows[-1]['request_id']+'.response.json'))
    (out/'late-status.json').write_bytes(raw)
    assert before=={str(p.relative_to(original)):sha(p.read_bytes())for p in original.rglob('*')if p.is_file()}
    report=dict(contributor='Monitor',run=original.name,rows=rows,
                original_client_received_tokens=sum(r['usage']['total_tokens']for r in rows[:-1]),
                late_service_only_tokens=rows[-1]['usage']['total_tokens'],
                actual_service_total_tokens=sum(r['usage']['total_tokens']for r in rows),
                original_termination=read(original/'events.json')['termination'],
                late_choices_not_dispatched=late['response']['choices'],semantic_requests=0,
                original_tree_unchanged=True,model_calls=0,physics_steps=0,
                scope='Original accepted services/PID births and all118 request/response/token records reconciled '
                      'read-only. Client117 received, late service-only output not delivered to original Agent '
                      'or body. No new inference/replay/action, no task-score or physical-success change. '
                      'Remote second copy and strict service release handled separately after this audit.')
    (out/'audit.json').write_text(json.dumps(report,indent=2));print('all118 original service records matched; late output quarantined, no resubmission')


if __name__=='__main__':main(*sys.argv[1:])
