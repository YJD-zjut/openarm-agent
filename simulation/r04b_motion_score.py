"""Offline only. Force and geometry are not policy observations."""
from r04a_transfer_score import read,SIDE
import json,sys,math

def score(tag):
    p,meta,samples,loads,frames=read(tag)
    if tag in ('R04S145','R04S146','R04S213','R04S214'):
        assert frames[:90]==read('R04S141')[-1][:90]
    bounds=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    terminal=[r for r in samples if r['terminal']]
    records=[]
    for b,x in zip(bounds,terminal,strict=True):
        k=b['end']
        assert abs(k*.05-x['time'])<1e-8
        o=x['objects']['19']
        cmd=b.get('cmd') or {}
        fs=loads[25*b['start']:25*k]
        records.append(dict(step=k,action=x['action'],stop=b['error'],status=b['receipt']['status'],
            sides=sorted({SIDE[g] for g,obj,ok in x['fingers'] if ok and obj==19}),
            rise_mm=(o['xyz'][2]-terminal[0]['objects']['19']['xyz'][2])*1000,
            neighbor_mm=math.dist(x['objects']['21']['xyz'],terminal[0]['objects']['21']['xyz'])*1000,
            links=o['links'],clearance_mm=o['clearance']*1000,site_zz=x['basis'][8],measured_quat=b['end46']['quat'],
            peak_table_N=max((f['solve_z_N'][1] for f in fs),default=None),
            first_touch_vz=next((f['pre_vz'] for f in fs if f['solve_z_N'][1]>0),None),
            table_impulse_Ns=sum(f['solve_z_N'][1] for f in fs)*.002,
            cmd=cmd,tcp=x['tcp']))
    return dict(tag=tag,meta=meta,boundaries=records)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([score(k) for k in sys.argv[1:]],indent=1))
