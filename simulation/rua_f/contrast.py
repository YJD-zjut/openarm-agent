"""Independent raw comparison of matched prefixes, transfer and commanded path."""
import json,sys,gzip
from pathlib import Path
import numpy as np
from .loads import channels
if not __debug__:raise RuntimeError('assertions required')


def contrast(b,c):
    prefixes=[]
    output={}
    for folder in (b,c):
        r=json.loads((folder/'profile.json').read_bytes())
        a=r['stages']
        exit_key=next(k for k in a if k.startswith('withdraw'))
        t=a[exit_key]['start_s']
        trace=np.load(folder/'physics.npz')
        prefixes.append({k:trace[k][trace['time']<=t] for k in trace})
        xyz=[]
        transfer={}
        hit=[]
        with gzip.open(folder/'solve.jsonl.gz') as f:
            for row in map(json.loads,f):
                if row['target']!=r['block']:continue
                if row['stage'] in ('lift','lower','release'):
                    transfer[row['stage']]=[row['solve_s'],*channels(row,[0,0,1])]
                if row['solve_s']>=t:
                    xyz.append(row['tcp_m'])
                    if any(j['role']=='hand' for j in row['contacts']):hit.append(row)
        x=np.array(xyz)
        output[folder.name]=dict(solved_tcp_xy_from_low_peak_mm=1000*np.linalg.norm(x[:,:2]-x[0,:2],axis=1).max(),
            transfer=transfer,first_withdraw_contact=hit[0] if hit else None,solves_with_contact=len(hit),
            withdrawal_s=(r['n']*.001-t),min_axis_bound=r.get('min_sampled_axis_bound_mm_finger_s'),
            max_balance_N=r['max_balance_error_N'])
    for k,v in prefixes[0].items():assert np.array_equal(v,prefixes[1][k]),k
    return dict(prefix_samples=len(prefixes[0]['time']),runs=output)


if __name__=='__main__':
    root=Path(sys.argv[1])
    def folder(tag):return root/'runs'/(root/(tag+'.log')).read_text().splitlines()[0].split()[-1]
    print(json.dumps({k:contrast(folder('B'+k),folder('C'+k)) for k in ('01','02')},indent=2))
