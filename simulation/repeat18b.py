from vision18b import *
dst=R/'repeat18b';dst.mkdir()
p=R/'held18b'
rows=list(map(json.loads,(p/'index.jsonl').read_text().splitlines()))
inputs={(x['i'],x['q'],x['m']):read(p/f"{x['k']}.request.json") for x in rows}
jobs=list(itertools.product([15,28,41],['butter','chocolate pudding','tomato sauce'],['GG','GH','HG','HH']))
random.Random(1804).shuffle(jobs)
for k,(i,q,m) in enumerate(jobs):
    req=json.loads(json.dumps(inputs[i,q,m[0]]))
    req['messages'][0]['content'].append(inputs[i,q,m[1]]['messages'][0]['content'][1])
    (dst/f'{k}.request.json').write_text(json.dumps(req))
    st=time.monotonic();out=local(req);sec=time.monotonic()-st
    (dst/f'{k}.response.json').write_text(json.dumps(out))
    with (dst/'index.jsonl').open('a') as f:print(json.dumps(dict(k=k,i=i,j=i,q=q,m=m,sec=sec)),file=f)
