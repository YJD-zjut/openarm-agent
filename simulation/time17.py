"""Exploratory control: replay exact near request substituting only terminal RGB."""
from pilot17 import *
def main():
    out=D/'time'
    out.mkdir()
    readlog=lambda k:list(map(json.loads,(D/(k+'.jsonl')).read_text().splitlines()))
    dec=readlog('decisions')
    bag=[]
    for p in readlog('physical'):
        i=p['scene']
        if i>=1708:continue
        t=dec[i-1700]['t']
        req=json.loads((D/f'{i}near.request.json').read_text())
        image=Path('runs')/p['run']/'terminal17.png'
        req['messages'][0]['content'][1]['image_url']['url']='data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode()
        st=time.monotonic()
        raw=local(req)
        (out/f'{i}.json').write_text(json.dumps(dict(request=req,response=raw,wall=time.monotonic()-st)))
        s=raw['choices'][0]['message']['content'].strip()
        if s in ('L','R'):
            x=pair(Path('runs/cross14')/str(i))['LR'.index(p['choice'])]
            bag.append(dict(i=i,label=t if s==p['choice'] else T[1-T.index(t)],feature=x.tolist()))
    pred={d['i']:read(bag,pair(Path('runs/cross14')/str(d['i'])),d['t'],d['a']['far'])[0] for d in dec[8:]}
    (out/'pred.json').write_text(json.dumps(dict(bag=bag,pred=pred)))
if __name__=='__main__':main()
