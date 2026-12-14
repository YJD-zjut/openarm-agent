"""One pre-action semantic check. No privileged data, no veto."""
import base64, io, json, time, sys
from pathlib import Path
from PIL import Image, ImageDraw
from agent import local

def read(p):
    return json.loads(p.read_text())

def verify(p, oid, dest, mode):
    row=read(p/(oid+'.json'))
    src=row['source']
    im=Image.open(p/(src['revision']+'.png')).convert('RGB')
    m=Image.open(p/(oid+'.png')).convert('L')
    assert m.size==im.size
    x,y,r,b=m.getbbox()
    ImageDraw.Draw(im).rectangle((max(x-2,0),max(y-2,0),min(r+1,im.width-1),min(b+1,im.height-1)),outline='#00ffff',width=2)
    if mode=='crop':
        pad=max(12,max(r-x,b-y)//3)
        im=im.crop((max(0,x-pad),max(0,y-pad),min(r+pad,im.width),min(b+pad,im.height)))
    im.save(dest.with_suffix('.png'))
    url='data:image/png;base64,'+base64.b64encode(dest.with_suffix('.png').read_bytes()).decode()
    q='Is the object inside the cyan rectangle '+row['query']+'? Reply only yes, no, or unknown.'
    payload=dict(model='qwen4',messages=[dict(role='user',content=[dict(type='image_url',image_url=dict(url=url)),dict(type='text',text=q)])],temperature=0,max_tokens=1536,reasoning_effort='low')
    dest.with_suffix('.request.json').write_text(json.dumps(payload))
    t=time.monotonic()
    resp=local(payload)
    dest.with_suffix('.response.json').write_text(json.dumps(dict(elapsed=time.monotonic()-t,response=resp,oid=oid)))
    ans=(resp['choices'][0]['message'].get('content') or '').strip().lower().rstrip('.')
    return ans if ans in ('yes','no') else 'unknown'

def offline(root,out):
    out.mkdir()
    for i,k in enumerate(['P2','P','J2','C','C2','J']):
        p=root/read(root/'Q18f'/k/'run.json')['run']
        e=read(p/'events.json')
        args={z['id']:json.loads(z['function']['arguments']) for m in read(p/'history.json') for z in m.get('tool_calls',[])}
        c=next((c for c in e['calls'] if c['tool']=='prepare_grasp_preview' and c['result'].get('options')),None)
        if not c:
            print(k,'no preview',flush=True);continue
        for mode in (['full','crop'] if i%2==0 else ['crop','full']):
            print(k,mode,verify(p,args[c['id']]['object_id'],out/(k+'_'+mode),mode),flush=True)

if __name__=='__main__':
    if sys.argv[1]=='offline':
        offline(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        from run18f import Review,run
        class Pre(Review):
            checked=False
            def call(self,s,n,a,e):
                z=super().call(s,n,a,e)
                if n=='prepare_grasp_preview' and z.get('options') and not self.checked:
                    self.checked=True
                    ans=verify(s.run,a['object_id'],s.run/'identity','full')
                    z['independent_visual_estimate']=dict(question='Does the selected region match the locate query?',answer=ans,fallible=True)
                return z
        for k in sys.argv[2:]:
            run(k,experiment=Pre(sys.argv[1],k))
