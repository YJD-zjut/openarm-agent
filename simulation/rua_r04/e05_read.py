"""R04M-D25. Offline join of the final E05 wires with closed service archives."""
from collections import Counter
from pathlib import Path
import json, os

root = Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-jobs'
read = lambda f: json.loads(f.read_bytes())
out = {}
for gpu, tag in enumerate(('A09','A10','A13','A14')):
    client = root/('R04M-'+tag)
    assert (client/'exit').read_text().split()[-1] == '0'
    p = Path('runs')/Path((client/'log').read_text().splitlines()[-1]).name
    ev = read(p/'events.json')
    server = root/f'R04M-SVC09G{gpu}'/'server'
    stop = read(server/'monitor_stop.json')
    keys, tokens, misses = set(), 0, []
    for i in range(len(ev['requests'])):
        req = read(p/f'{i}.request.json')
        rep = read(p/f'{i}.response.json')
        assert req['temperature']==0 and req.get('max_tokens') is None
        cid = rep['client_request_id']
        matches = [f for f in server.glob('*.wire') if read(f)['client_request_id']==cid]
        wire, = matches
        assert wire.stem not in keys and read(wire)==dict(req,client_request_id=cid)
        keys.add(wire.stem)
        original = read(wire.with_suffix('.response'))
        if rep.get('delivery')=='unknown':
            misses.append(dict(i=i,key=wire.stem,server_error=original.get('error')))
        else:
            assert original=={k:v for k,v in rep.items() if k!='delivery'}
            assert rep['capacity']==262144 and bool(rep['thinking_mode'])==(gpu>=2)
        tokens+=(rep.get('usage') or {}).get('total_tokens',0)
    assert keys=={f.stem for f in server.glob('*.wire')}=={f.stem for f in server.glob('*.response')}
    assert not stop['pending'] and len(keys)==stop['pairs']
    reject = [c for c in ev['calls'] if c['result'].get('error')=='operation_identity']
    result = dict(run=p.name,wire_count=len(keys),tokens_known=tokens,missing=misses,
                  termination=ev['termination'],identity_rejections=len(reject),
                  missing_after=sum(c['result'].get('supplied_after_operation') is None for c in reject),
                  tools=Counter(c['tool'] for c in ev['calls']),wall_s=ev['wall_s'])
    print(tag, result)
    out[tag]=result
(Path(os.environ['R04_OUTPUT'])/'summary.json').write_text(json.dumps(out,indent=2))
