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
        if k==37:
            assert '黄色长方盒' in j('history')[1]['content']
            e=j('evaluation')
            dx=float(np.linalg.norm(x[-1,:2]-[.30,-.09]))
            assert abs(dx-e['objects'][0]['zone_error_m'])<1e-9
            tokens=0
            times=[]
            calls=[]
            for i in range(e['requests']):
                request=j(f'{i}.request')
                r=j(f'{i}.response')
                assert r['model']=='Qwen3.5-4B' and r['delivery']=='reply_received'
                assert request['messages']==j('history')[:len(request['messages'])]
                tokens+=r['usage']['total_tokens']
                calls.extend(c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls') or [])
            delivered=[]
            messages=j(f"{e['requests']-1}.request")['messages']
            for i,msg in enumerate(messages):
                if not isinstance(msg.get('content'),list):continue
                ref=json.loads(messages[i-1]['content'])['snapshot_id']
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
                       zone_mm=dx*1000,signal=j('intervention'),aggregate=e['placed'],target=e['objects'][0]['placed'])
        yield out

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([r for k in [37,44] for r in review(Path(sys.argv[1]),k)],indent=2))
