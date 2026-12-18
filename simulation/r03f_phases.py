"""Read-only measurement of a recorded transfer. No substitution for the registered score."""
import gzip,json,math,sys
from r03f_evidence import events,root
from r03d_place_score import score

def phases(tag):
    log=events(tag)
    d=root/tag
    audit=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    rows=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    boundaries=[r for r in rows if r['terminal']]
    obj=lambda r:r['objects']['19']
    if not boundaries or boundaries[0]['action']!='reset':raise ValueError('initial state missing')
    origin=obj(boundaries[0])['xyz'][0]
    prior=None
    result=[]
    for row,c in zip(boundaries,audit,strict=True):
        receipt=c['receipt']
        if row['key'][0]!=receipt['execution']:raise ValueError('wrong execution')
        if receipt['status']=='unknown' or c['errors'] or c['error']:
            result.append(dict(action=row['action'],stop=receipt['status'],first=receipt['first']))
            break
        x=obj(row)['xyz'][0]
        point=dict(t=row['time'],action=row['action'],object_minus_x_mm=1000*(origin-x),
                   gap_mm=1000*obj(row)['clearance'],support_links=obj(row)['links'])
        if prior is not None:
            dx=1000*(x-obj(prior)['xyz'][0])
            tcp=1000*(row['tcp'][0]-prior['tcp'][0])
            point.update(tcp_dx_mm=tcp,object_dx_mm=dx,relative_dx_mm=dx-tcp)
        result.append(point)
        prior=row
    strict=score(tag)
    if 'dx_m' in strict and not math.isclose(-strict['dx_m']*1000,result[-1]['object_minus_x_mm'],abs_tol=1e-10):
        raise ValueError('terminal displacement mismatch')
    return dict(tag=tag,phases=result,unknown=log[-1]['unknown'],registered_detail=strict)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:print(json.dumps(phases(tag),allow_nan=False))
