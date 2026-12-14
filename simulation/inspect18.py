"""Offline, diagnose preflight conditions on archived measurements."""
from stats17b import *
from limits13 import bounds
for path in sorted((R/'V18').glob('*/run.json')):
    folder=R/read(path)['run']
    d=np.load(folder/'1.npz')
    lo,_=bounds(float(d['base_z']),float(d['surface']))
    tools=read(folder/'events.json')['calls']
    hist=read(folder/'history.json')
    args={t['id']:t['function']['arguments'] for m in hist for t in m.get('tool_calls') or []}
    for c in tools:
        r=c['result']
        if 'options' not in r:continue
        key=json.loads(args[c['id']])['object_id']
        obj=next(x['result'] for x in tools if x['result'].get('id')==key)
        meta=read(folder/(key+'.json'))
        print(json.dumps(dict(key=path.parent.name,call=c['i'],query=meta['query'],camera=meta['source']['camera'],high_mm=obj['high_m']*1000,clearance_deficit_mm=1000*(lo+.003-obj['high_m']),choices=len(r['options']),rejection=r['rejection'])))
