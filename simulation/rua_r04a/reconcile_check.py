from rua_r04a.reconcile import read,catalog,classify
from pathlib import Path
import os,sys,json
out=Path(os.environ['R04_OUTPUT'])
j=out.parent
idx=catalog(j/'R04M-SVC10G1/server')
for label in ['RA04G1','RA06G1']:
    p=j/('R04M-'+label)
    req,rep=read(p/'0.wire'),read(p/'0.response')
    status=classify(idx,req,rep)
    print(label,status)
    assert status==('received_model_reply' if label=='RA04G1' else 'received_service_failure')
    assert classify(idx,dict(req,messages=[]),rep)=='wire_mismatch'
    assert classify(idx,req,dict(rep,raw='tamper'))=='reply_mismatch'
    assert classify(idx,req,dict(client_request_id=rep['client_request_id'],delivery='unknown'))=='server_only_'+status[9:]
    f=idx[rep['client_request_id']]
    dest=out/label;dest.mkdir()
    for name in ('wrong','duplicate'):(dest/(name+'.wire')).write_bytes(f.read_bytes())
    (dest/'wrong.response').write_bytes(f.with_suffix('.response').read_bytes())
    assert classify({rep['client_request_id']:dest/'wrong.wire'},req,rep)=='identity_unbound'
    try:catalog(dest)
    except ValueError:pass
    else:raise AssertionError('duplicate')
for label,svc in [('A12','08G3A'),('A08','08G1A')]:
    p=Path(sys.argv[1])/(j/('R04M-'+label)/'log').read_text().split()[1]
    i=len(list(p.glob('*.response.json')))-1
    req,rep=read(p/f'{i}.request.json'),read(p/f'{i}.response.json')
    idx=catalog(j/f'R04M-SVC{svc}/server')
    status=classify(idx,req,rep)
    print(label,i,status,rep.get('delivery'))
    assert status==('pending_unknown' if label=='A12' else 'identity_unbound')
