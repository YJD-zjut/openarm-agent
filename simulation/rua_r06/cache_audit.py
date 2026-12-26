"""Actual backend-reported reuse and latency. No estimate of counterfactual savings."""
import json,sys,hashlib
from pathlib import Path
from statistics import median
from rua_r06.reconcile import lines,check


def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','unfinished')
    starts={e['turn']:e for e in ev if e['kind']=='preflight'}
    deliveries={e['wire']:e for e in ev if e['kind']=='delivery'}
    rows=[];spent=0
    for e in ev:
        if e['kind']!='charge':continue
        n=e['turn'];p=starts[n]
        raw=(root/f'{n}.wire').read_bytes();h=hashlib.sha256(raw).hexdigest()
        check(h==p['wire'] and h in deliveries,'original request')
        result=json.loads((root/f'{n}.response').read_bytes())
        timing=result['timings'];u=result['usage']
        check(u['prompt_tokens']==timing['cache_n']+timing['prompt_n']==p['flat'],'prompt')
        check(u['completion_tokens']==timing['predicted_n'],'generation')
        check(u['total_tokens']==u['prompt_tokens']+u['completion_tokens'],'total')
        spent+=u['total_tokens'];check(e['spent']==spent,'ledger accounting')
        end=deliveries[h]['wall_ns'];check(end>=p['wall_ns'],'clock')
        rows.append(dict(turn=n,wire=h,cached=timing['cache_n'],fresh=timing['prompt_n'],
            completion=timing['predicted_n'],prefill_ms=timing['prompt_ms'],decode_ms=timing['predicted_ms'],
            request_interval_ms=(end-p['wall_ns'])/1e6,
            context_layout_sha256=hashlib.sha256(json.dumps(p.get('segments'),separators=(',',':')).encode()).hexdigest(),response_sha256=hashlib.sha256((root/f'{n}.response').read_bytes()).hexdigest()))
    groups={label:[r for r in rows if bool(r['cached'])==flag] for label,flag in [('reused',True),('uncached',False)]}
    return dict(run=root.name,requests=len(rows),tokens=spent,
        groups={k:dict(n=len(a),median_prefill_ms=median(r['prefill_ms'] for r in a) if a else None,
            median_request_ms=median(r['request_interval_ms'] for r in a) if a else None) for k,a in groups.items()},
        cached=sum(r['cached'] for r in rows),fresh=sum(r['fresh'] for r in rows),generated=sum(r['completion'] for r in rows),
        rows=rows,scope='Real backend timings and token accounting. Unmatched prompt lengths and model actions. Reuse is not learned knowledge; no causal speedup, KV residency bytes, per-request VRAM peak or actual cache-key proof.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
