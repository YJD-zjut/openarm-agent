"""F346 fixed-input forecast joined to F342/F345 physical outcomes."""
from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic
from .alignment_response import select
from .alignment_probe import signals,check


def main():
    job=Path(os.environ['R04_OUTPUT'])
    prior=Path(__file__).parent
    records={}
    for pair in json.loads((prior/'F342/report.json').read_bytes())['pairs']:
        z=pair['origin']
        records[(z['source'],z['index'])]='F342',pair['cases']
    for x in json.loads((prior/'F345/report.json').read_bytes())['rows']:
        for tag,i in x['source']:
            check((tag,i) not in records,'duplicate')
            records[tag,i]='F345',x
    rows=[]
    cache={}
    for tag in sorted({k for k,i in records}):
        for info,data,_,_ in signals(tag):
            src,obs=records.pop((tag,info['index']))
            key=sha256(json.dumps(data,default=lambda a:a.tolist(),sort_keys=True).encode()).hexdigest()
            if key not in cache:
                start=monotonic()
                decision=select(**data)
                cache[key]=(decision,monotonic()-start)
            choice,elapsed=cache[key]
            rows.append(dict(origin=tag,index=info['index'],input_sha256=key,
                prediction=choice,elapsed_s=elapsed,paired=src,original=obs['original']['stop'],
                all_matched=obs['matched']['stop'],selected=obs[choice['mode']]['stop']))
    check(not records,'missing')
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),rows=rows,distinct=len(cache),
        scope='Forecast first. Join preexisting sealed solved outcomes afterwards. '
        'Solely the alignment. Does not predict neighboring closure or support.'),
        indent=1,allow_nan=False))


if __name__=='__main__':main()
