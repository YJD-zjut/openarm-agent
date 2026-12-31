"""Local Basalt Qwen4 384px adapter. Never mutate the full episode history."""
import base64,hashlib,http.client,io,json,time
from PIL import Image

def compact(payload):
    return {**payload,'messages':[
        {k:v for k,v in m.items() if k!='reasoning_content' or m['role']!='assistant'}
        for m in payload['messages']]}

def post(path,data):
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=30)
    try:
        c.request('POST',path,json.dumps(data),{'Content-Type':'application/json'})
        r=c.getresponse()
        if r.status!=200:raise ValueError('template/tokenizer unavailable')
        return json.load(r)
    finally:c.close()

def count(payload, *, native_openarm=False):
    if payload['model']!='qwen4':raise ValueError('unsupported model')
    images=0
    size,rows=((640,480),300) if native_openarm else ((384,384),144)
    for m in payload['messages']:
        if not isinstance(m.get('content'),list):continue
        for part in m['content']:
            if part['type']=='text':continue
            u=part['image_url']['url']
            if not u.startswith('data:image/png;base64,'):raise ValueError('non-local image')
            with Image.open(io.BytesIO(base64.b64decode(u.split(',')[1],validate=True))) as img:
                if img.size!=size or (native_openarm and img.format!='PNG'):raise ValueError('unsupported image size')
            images+=1
    p=post('/apply-template',payload)['prompt']
    if p.count('<|image_pad|>')!=images:raise ValueError('visual template drift')
    return len(post('/tokenize',{'content':p})['tokens'])+(rows-1)*images

def invoke(payload,folder,send):
    start=time.monotonic()
    wire=compact(payload)
    n=count(wire)
    raw=json.dumps(wire).encode()
    sha=hashlib.sha256(raw).hexdigest()
    (folder/(sha+'.wire')).write_bytes(raw)
    stop=n+wire['max_tokens']>32768
    row=dict(prompt=n,wire=sha,preflight_s=time.monotonic()-start,blocked=stop)
    try:
        if stop:return {'error':'context_limit_before_dispatch'}
        result=send(wire)
        row['reported']=(result.get('usage') or {}).get('prompt_tokens')
        if row['reported'] not in (None,n):
            (folder/(sha+'.rejected')).write_text(json.dumps(result))
            return {'error':'token_count_drift'}
        return result
    finally:
        with (folder/'context.jsonl').open('a') as f:print(json.dumps(row),file=f)
