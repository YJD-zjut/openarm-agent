"""Four independent existing GPUs, native configured bound. No robot objects or tools."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
import sys
from pathlib import Path
from time import monotonic_ns

from rua_g2.service import Native,PROFILE

CAP=262144
MODE=sys.argv[1] if len(sys.argv)>1 else 'native'
if MODE not in ('native','chunk','sdpa','efficient'):raise ValueError(MODE)
PLAN=({0:[1000,16384],1:[1000,16384,65536,131072],2:[1000,16384,98304,196608],
       3:[1000,16384,131072,262124,262126]} if MODE=='efficient' else {0:[1000,16384],1:[1000,16384,65536,131072],2:[1000,16384,98304,196608],
       3:[1000,16384,131072,262126]} if MODE=='sdpa' else {0:[1000,16384],1:[1000,16384,65536,131072],2:[1000,16384,65536,131072],
       3:[1000,16384,65536,131072]} if MODE=='chunk' else
      {0:[32768,49152,65536],1:[65536,81920,98304],2:[98304,114688,131072],3:[131072,196608,262126]})

def run(gpu):
    folder=Path(os.environ['R04_OUTPUT'])/str(gpu)
    folder.mkdir()
    client=Native(CAP,port=18440+gpu,timeout=1800)
    results=[]
    # size is a diagnostic input length, never an Agent decision/output budget.
    for size in [1,*PLAN[gpu]]:
        req=dict(model='qwen4',profile=PROFILE,temperature=0,tools=[],reasoning_effort='low',
                 messages=[dict(role='user',content=' x'*size+'\n请仅回复 OK。')])
        raw=json.dumps(req).encode()
        (folder/(str(size)+'.wire')).write_bytes(raw)
        start=monotonic_ns()
        reply=client(req)
        end=monotonic_ns()
        (folder/(str(size)+'.response')).write_text(json.dumps(reply))
        result=dict(gpu=gpu,sample_size=size,wire=sha256(raw).hexdigest(),start_ns=start,end_ns=end,
                    **{k:reply.get(k) for k in ('delivery','error','transport','seconds','peak_bytes',
                        'prompt_tokens','available_tokens','usage','bridge_request_id','client_request_id','stop','prefill_chunk_size','prefill_scope','token_ids','attention_backend')})
        results.append(result)
        with (folder/'results.jsonl').open('a') as f:print(json.dumps(result),file=f)
        print(json.dumps(result),flush=True)
        if reply.get('delivery')!='reply_received' or reply.get('error'):
            break
    return results

if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,range(4)))
    (out/'summary.json').write_text(json.dumps(results,indent=2))
    # Expected resource failures are data. No physics is present to recover or replay.
