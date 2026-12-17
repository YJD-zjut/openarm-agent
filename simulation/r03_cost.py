"""Cost and delivery index for isolated R03 artifacts."""
from pathlib import Path
import json
def summarize(root):
    for p in sorted(root.iterdir()):
        if not p.is_dir():continue
        calls=[]
        for f in sorted(p.glob('*.response'),key=lambda g:int(g.stem)):
            out=json.loads(f.read_bytes())
            t=out['timings']
            u=out['usage']
            calls.append(dict(turn=f.stem,prompt=u['prompt_tokens'],completion=u['completion_tokens'],cached=t.get('cache_n'),service_ms=t['prompt_ms']+t['predicted_ms']))
        yield dict(trial=p.name,calls=calls,total=sum(x['prompt']+x['completion'] for x in calls),steps=sum(1 for _ in open(p/'evaluation/trace.jsonl')) if (p/'evaluation/trace.jsonl').exists() else 0)
if __name__=='__main__':
    items=list(summarize(Path('r03_data')))
    Path('r03_data/cost.json').write_text(json.dumps(items,indent=2))
    for item in items:print(item['trial'],len(item['calls']),item['total'],item['steps'])
    print(sum(len(d['calls']) for d in items),sum(d['total'] for d in items),sum(d['steps'] for d in items))
