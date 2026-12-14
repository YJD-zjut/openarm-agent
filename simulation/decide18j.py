"""Paired, fresh offline decisions. No labels, evaluation traces or historical answers."""
import io,base64,time,json,sys
from track18j import frames,Image,Path,read
from agent import local
def image(a):
    b=io.BytesIO();Image.fromarray(a).save(b,format='PNG')
    return dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()))
def pair(name,i,out):
    start=time.monotonic()
    b,a,z=frames(Path('runs')/name)
    (out/(name+'.track.json')).write_text(json.dumps(dict(estimate=z,elapsed=time.monotonic()-start)))
    imgs=[image(d[c]) for d in (b,a) for c in ('agentview','robot0_eye_in_hand')]
    prompt='Task: pick up the orange juice and place it in the basket. Images in order: before placement global and wrist, after release and withdrawal global and wrist. Choose your next decision. Reply with exactly one word: confirm (task achieved), recheck (insufficient evidence), or recover (task failed).'
    for mode in (['raw','delta'] if i%2==0 else ['delta','raw']):
        note='' if mode=='raw' else ('\nEstimated receiving-region translation from RGB-D, world XY mm, 10 mm grid; not a task verdict. Match and static are geometric support fractions for best translation and zero translation. '+json.dumps(z))
        req=dict(model='qwen4',messages=[dict(role='user',content=imgs+[dict(type='text',text=prompt+note)])],max_tokens=1536,temperature=0,reasoning_effort='low')
        base=out/(name+'_'+mode)
        base.with_suffix('.request.json').write_text(json.dumps(req))
        t=time.monotonic();r=local(req)
        base.with_suffix('.response.json').write_text(json.dumps(dict(elapsed=time.monotonic()-t,response=r)))
        print(name,mode,str(r['choices'][0]['message'].get('content'))[:45],r['usage']['total_tokens'],flush=True)
if __name__=='__main__':
    out=Path('../../v18j/decisions');out.mkdir()
    for i,(group,k) in enumerate([('IV','J'),('JA','J3'),('IB','J'),('IX','J3'),('JA','J'),('IE','J'),('II','J')]):
        pair(read(Path('runs')/(group+'18f')/k/'run.json')['run'],i,out)
