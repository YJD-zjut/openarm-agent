"""H10 CR: exact original unsent drafts, fixed model-native counts, no send."""
from r03_context import shrink
from r01_v2_agent import count
from pathlib import Path
import json
def test(p):
    f=max(p.glob('*.wire'),key=lambda x:int(x.stem))
    if f.with_suffix('.response').exists():return
    w=json.loads(f.read_bytes())
    spent=sum(json.loads(g.read_bytes())['usage']['total_tokens'] for g in p.glob('*.response'))
    msgs=w['messages']
    shorter=shrink(msgs)
    assert shorter[:2]==msgs[:2] and shorter[-1]==msgs[-1]
    for k,m in [('original',msgs),('refs',shorter)]:
        n=count(dict(w,messages=m),{})
        print(p.name,k,n,spent,'fits',n+4096<=32768 and spent+n+4096<=160000)
if __name__=='__main__':
    for k in ('base4102','plan4102'):test(Path(Path('/tmp/r03/'+k).read_text().splitlines()[0]))
