"""Authorized single pair only. Input bytes from the verified connection archive."""
import base64,hashlib,http.client,json,tarfile,time
from pathlib import Path
from r01_v2_count import count,check,usage
root=Path('../../R01')
folder=root/'v2ready'
archive=root/'v2run/raw.tgz'
sha=lambda x:hashlib.sha256(x).hexdigest()
if sha(archive.read_bytes())!='0017a811dcfd4370ffc5b5b13036dc1d975d55c85c579fe6d22a6225d2dcb79c':
    raise ValueError('archive')
def skeleton(w):
    for i in w['messages'][0]['content']:
        i.pop('image_url',None)
    return w
ref=skeleton(json.loads((root/'v2/p0-1.wire').read_bytes()))
pairs=[]
with tarfile.open(archive) as t:
    for i,color in [(4,'red'),(5,'blue')]:
        raw=t.extractfile('./71-'+color+'.wire').read()
        w=json.loads(raw)
        a=dict(index=i,sha256=sha(raw),images_sha256=[sha(base64.b64decode(p['image_url']['url'].split(',')[1]))
             for p in w['messages'][0]['content'] if 'image_url' in p])
        n=count(w,a)
        check(n,0)
        if skeleton(w)!=ref or len(a['images_sha256'])!=2:
            raise ValueError('input')
        pairs.append((i,raw,a,n))
with (folder/'freeze.json').open('x') as f:
    json.dump([x[2] for x in pairs],f)
with (folder/'p045.jsonl').open('x') as log:
    for i,raw,a,n in pairs:
        c=http.client.HTTPConnection('127.0.0.1',11439,timeout=75)
        start=time.monotonic()
        try:
            c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
            r=c.getresponse()
            b=r.read()
            (folder/f'{i}.response').write_bytes(b)
            out=json.loads(b)
            a.update(status=r.status,usage=out.get('usage'))
            usage(n,out)
            choice=out['choices'][0]
            a.update(finish=choice['finish_reason'],answer=choice['message']['content'],
                     calls=bool(choice['message'].get('tool_calls')))
        finally:
            c.close()
            a['seconds']=time.monotonic()-start
            print(json.dumps(a),file=log,flush=True)
