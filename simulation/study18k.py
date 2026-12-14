from geometry18k import *
from decide18j import image,local
import time,random,sys
base=Path('../../v18k')
def cells():
    for k in ['J','J3','J4','J5']:
        for g in ['JD' if k=='J5' else 'JA','KO']:
            for f in [0.,1.9 if g=='KO' else 2.4]:yield k,g,f
def task(k,g,f):
    p=Path('runs')/read(Path('runs')/(g+'18f')/k/'run.json')['run']
    folder=base/f'{k}_{g}_{f}'
    with np.load(folder/'after.npz') as a:
        b,t,r=measure(p,a)
        images=[image(d[c]) for d in (b,a) for c in ['agentview','robot0_eye_in_hand']]
    return images,t,r
if __name__=='__main__':
    order=list(cells());random.Random(181).shuffle(order)
    if 'dev' in sys.argv:
        for k,g,f in order:
            if k=='J':print(g,f,task(k,g,f)[1:])
        sys.exit()
    out=base/'decisions';out.mkdir()
    for i,(k,g,f) in enumerate(order):
        ts=time.monotonic();imgs,t,r=task(k,g,f)
        folder=out/f'{k}_{g}_{f}';folder.mkdir()
        (folder/'features.json').write_text(json.dumps(dict(t=t,r=r,seconds=time.monotonic()-ts)))
        for j in range(4):
            mode=(i+j)%4
            prompt='Task: pick up the orange juice and place it in the basket. Images: before placement global and wrist, then current global and wrist. Reply exactly one word for your next decision: confirm (achieved), recheck (insufficient evidence), recover (failed).'
            if mode&1:prompt+='\nRGB-D basket translation estimate, world XY mm (10 mm grid): '+json.dumps({key:t[key] for key in ['status','xy_mm'] if key in t})
            if mode&2:prompt+='\nRGB-D visible geometry proxy, patch identity and depth uncertain: '+json.dumps(r)
            req=dict(model='qwen4',messages=[dict(role='user',content=imgs+[dict(type='text',text=prompt)])],max_tokens=1024,temperature=0,reasoning_effort='low')
            (folder/f'{mode}.request.json').write_text(json.dumps(req))
            t0=time.monotonic();response=local(req)
            (folder/f'{mode}.response.json').write_text(json.dumps(dict(seconds=time.monotonic()-t0,response=response)))
            print(folder.name,mode,str(response['choices'][0]['message'].get('content'))[:32],flush=True)
