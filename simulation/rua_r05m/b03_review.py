"""Archive paired remote originals and recompute identity, inputs and progress."""
import json,os,subprocess,time,hashlib
from pathlib import Path
out=Path(os.environ['R04_OUTPUT'])
prev=out.parent/'M05-POST17/vlm-server/service'
orig=json.loads((out.parent/'M03-B03A/audit.json').read_bytes())
read=lambda p:json.loads(p.read_bytes())
report={}
for name in ['S32','S33']:
    tag='R05M-M03-'+name
    remote='/data/vla/YJD_rua/experiments-lite/'+tag
    while subprocess.run(['ssh','-T','-oRemoteCommand=none','evorua',f'test -f {remote}/watch.exit']).returncode:
        time.sleep(10)
    base=out/tag
    subprocess.run(['rsync','-a','-e','ssh -T -oRemoteCommand=none','evorua:'+remote+'/',str(base)+'/'],check=True)
    assert (base/'watch.exit').read_text().split()[-1]=='0' and read(base/'release.json')['absent']
    birth=read(base/'birth.json')
    for row in read(base/'results.json'):
        i=row['turn']
        ident=row['identity']
        assert ident['worker_pid']==birth['pids']['worker'] and ident['service_id']==tag and ident['run_id']==tag
        rid=ident['request_id']
        s=base/'service'
        assert read(s/(rid+'.identity.json'))==ident
        wire=read(s/(rid+'.wire.json'))
        assert wire==dict(read(prev/(orig[i]['id']+'.wire.json')),client_request_id=rid)
        response=read(s/(rid+'.response.json'))
        assert response['bridge_request_id']==ident['bridge_id'] and response['client_request_id']==rid
        load=lambda f:[json.loads(x) for x in (s/'requests'/rid/f).read_text().splitlines()]
        ev=load('events.jsonl')
        assert all(x['identity']==ident for x in ev)
        assert ev[-1]['phase']==row['phase']
        ids=[]
        for x in (load("tokens.jsonl") if (s/"requests"/rid/"tokens.jsonl").exists() else []):
            assert x["partial"] and x["start"]==len(ids)
            ids+=x["token_ids"]
        if row['phase']=='completed':
            assert ids==response['token_ids'] and len(ids)==row['usage']['completion_tokens']
            assert row['usage']['prompt_tokens']==orig[i]['prefill']
        else:assert not response.get('usage')
        if name=='S33':assert read(s/(rid+'.adaptation.json'))['methods_restored']
        res=load('resources.jsonl')
        assert all(x['identity']==ident for x in res)
        row.update(output_sha=hashlib.sha256(json.dumps(ids).encode()).hexdigest(),template_sha=hashlib.sha256(response.get('template','').encode()).hexdigest(),resources=res,seconds=response.get('seconds'),observed_tokens=len(ids))
        print(tag,i,row['phase'],row['peak'],len(ids),row['seconds'],flush=True)
        report.setdefault(i,{})[name]=row
for i,rows in report.items():
    if len(rows)==2 and all(r['phase']=='completed' for r in rows.values()):
        assert rows['S32']['template_sha']==rows['S33']['template_sha']
        print(i,'token sequence equal',rows['S32']['output_sha']==rows['S33']['output_sha'])
(out/'audit.json').write_text(json.dumps(report,indent=2))
