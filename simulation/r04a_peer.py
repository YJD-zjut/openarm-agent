"""Offline cross-check of management d425053f RA37/44. Never extract or execute archive code."""
import base64,sys,tarfile,hashlib,json,io
from pathlib import Path
import numpy as np


def review(folder,k):
    index={}
    for line in (folder/f'{k}.index.tsv').read_text().splitlines():
        sha,n,name=line.split('\t')
        assert name not in index
        index[name]=(sha,int(n))
    files={}
    with tarfile.open(folder/f'{k}.evidence.tar.xz') as t:
        for item in t:
            assert item.isfile() and item.name not in files
            data=t.extractfile(item).read()
            assert index[item.name]==(hashlib.sha256(data).hexdigest(),len(data))
            files[item.name]=data
    omitted=sorted(index.keys()-files.keys())
    for p in sorted({name.rsplit('/',1)[0]+'/' for name in files if name.endswith('/physics.npz')}):
        j=lambda key:json.loads(files[p+key+'.json'])
        with np.load(io.BytesIO(files[p+'physics.npz']),allow_pickle=False) as state:
            t=state['time'].ravel()
            q=state['qpos']
        contacts=j('contacts')
        assert len(t)==len(q)==len(contacts) and np.all(np.diff(t)>0)
        obj='block0'
        a=j('layout')[obj]
        x=q[:,a:a+3]
        hands={'openarm_right_'+side+'_finger_collision' for side in ('left','right')}
        hit=[{g for pair in row if obj in pair for g in pair if g!=obj} for row in contacts]
        out=dict(archive=k,run=p,files=len(files),omitted=[n for n in omitted if n.startswith(p)],frames=len(t),peak_mm=float(1000*(x[:,2].max()-x[0,2])),
                 opposed_free_last100=sum(hands<=s and 'front_table' not in s for s in hit[-100:]),
                 table_only_last100=sum(s=={'front_table'} for s in hit[-100:]))
        if k in (30,37):
            hist=j('history')
            is_place='0.30' in str(hist[1])
            e=j('evaluation')
            dx=float(np.linalg.norm(x[-1,:2]-[.30,-.09]))
            if is_place:assert abs(dx-e['objects'][0]['zone_error_m'])<1e-9
            tokens=0
            times=[]
            calls=[]
            missing=[]
            failed=[]
            messages=[]
            for i in range(e['requests']):
                request=j(f'{i}.request')
                r=j(f'{i}.response')
                assert r['model']=='Qwen3.5-4B' and r['delivery']=='reply_received'
                assert request['messages']==hist[:len(request['messages'])]
                if r.get('resource_failure'):
                    failed.append([i,r['reason'],r['accounting']])
                    continue
                messages=request['messages']
                for c in r['choices'][0]['message'].get('tool_calls') or []:
                    args=json.loads(c['function']['arguments'])
                    if args.get('gripper_command')=='close' and not args.get('snapshot_id'):
                        from backend import SCHEMA
                        from r04a_arguments import validate_call,NotStarted
                        from rua_r04a.close_contract import close_schema
                        name=c['function']['name']
                        reply,=[json.loads(m['content']) for m in hist if m.get('tool_call_id')==c['id']]
                        assert reply['error']=='stale_snapshot' and reply['dispatched'] is False
                        prior=reply['body_measurement']['operation_number']
                        validate_call(name,args,request['tools'],SCHEMA,prior)
                        merged=close_schema(request['tools'])
                        try:validate_call(name,args,merged,SCHEMA,prior)
                        except NotStarted as exc:
                            assert 'snapshot_id' in str(exc.feedback['issues']) and exc.feedback['dispatched'] is False
                        else:raise AssertionError('missing snapshot admitted')
                        validate_call(name,dict(args,snapshot_id='schema_probe_only'),merged,SCHEMA,prior)
                        missing.append(i)
                tokens+=r['usage']['total_tokens']
                calls.extend(c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls') or [])
            delivered=[]

            for i,msg in enumerate(messages):
                if not isinstance(msg.get('content'),list):continue
                ref=next(json.loads(x['content'])['snapshot_id'] for x in reversed(messages[:i]) if x['role']=='tool' and 'snapshot_id' in json.loads(x['content']))
                parts=msg['content']
                for pair in (0,2):
                    camera=parts[pair]['text']
                    image=base64.b64decode(parts[pair+1]['image_url']['url'].split(',')[1])
                    assert image==files[p+ref+camera+'.png']
                delivered.append(j(ref+'.body')['measurement']['time_s'])
            out['sent_images_pair_times']=delivered
            for name in files:
                if name.startswith(p) and name.endswith('.body.json'):
                    times.append(json.loads(files[name])['measurement']['time_s'])
            assert tokens==sum(e['tokens'].values())
            out.update(requests=e['requests'],tokens=tokens,calls=calls,snapshots=sorted(times),
                       missing_close=missing,failures=failed,zone_mm=dx*1000 if is_place else None,signal=j('intervention'),aggregate=e['placed'],target=e['objects'][0]['placed'])
        yield out

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([r for k in [30,37,44,49,29] for r in review(Path(sys.argv[1]),k)],indent=2))
