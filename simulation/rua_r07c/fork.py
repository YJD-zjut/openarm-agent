"""Post hoc counterfactual at one exact policy boundary. No robot connection."""
import json,base64,io,time,http.client
from hashlib import sha256
from pathlib import Path
from PIL import Image
from r01_v2_count import count
from r04b_window import room

def make(condition):
    src='c2b53cd6ef934a9d985af3c4f6dd6e39/16.wire'
    raw=(Path('runs')/src).read_bytes()
    assert sha256(raw).hexdigest()+'  '+src in Path('rua_r07c/results/R07S209/originals.sha256').read_text().splitlines()
    wire=json.loads(raw)
    tool,user=wire['messages'][-2:]
    data=json.loads(tool['content'])
    image=user['content'][1]['image_url']
    png=base64.b64decode(image['url'].split(',')[1])
    assert sha256(png).hexdigest()==data.pop('image_sha256')
    assert data['steps'][8:11]==[55,60,65] and data['columns']==4
    tool['content']=json.dumps(data,separators=(',',':'))
    frame=Image.open(io.BytesIO(png)).convert('RGB')
    assert frame.getpixel((160,253))[0]>100 and frame.getpixel((64,253))[2]>100
    patch=frame.crop((154,246,166,260))
    if condition!='original':
        frame.paste(frame.crop((58,246,70,260)),(154,246))
        if condition=='other':frame.paste(patch,(174,265))
    b=io.BytesIO()
    frame.save(b,'PNG')
    image['url']='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
    n=count(dict(wire,max_tokens=4096),{})
    wire['max_tokens']=room(n)
    return json.dumps(wire).encode(),n

if __name__=='__main__':
    jobs=[make(x) for x in ['original','blue','other','original']]
    assert jobs[0]==jobs[-1]
    for i,(raw,n) in enumerate(jobs,201):
        dst=Path('runs')/f'R07H{i}'
        dst.mkdir()
        (dst/'input.wire').write_bytes(raw)
        c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None)
        start=time.monotonic()
        try:
            c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
            r=c.getresponse()
            reply=r.read()
            (dst/'output.response').write_bytes(reply)
            assert r.status==200
        finally:c.close()
        a=json.loads(reply)
        row=dict(turn=i,sha256=sha256(raw).hexdigest(),wall=time.monotonic()-start,usage=a['usage'],calls=a['choices'][0]['message'].get('tool_calls'))
        (dst/'result.json').write_text(json.dumps(row,indent=2))
        print(i,n,str(row['calls'])[:150])
        assert n==a['usage']['prompt_tokens']
