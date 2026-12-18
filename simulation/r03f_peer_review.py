"""Independent checks from Monitor's published FM-01 subset, not the server originals."""
from pathlib import Path
import hashlib,json,sys

def check(base):
    data=lambda k:json.loads((base/k).read_bytes())
    ledger=data('ledger.json')
    f=(base/'SHA256SUMS').read_bytes()
    assert hashlib.sha256(f).hexdigest()=='97fbf396268a3291b1d2487332f7d32a74b95e6cbe9d3ea1a3b088d95627b44d'
    pairs=[line.split('  ./',1) for line in f.decode().splitlines()]
    files={k:v for v,k in pairs}
    assert len(files)==len(pairs)==927
    seen=set()
    missed=[]
    errors=[]
    terms={}
    for tag,a in ledger.items():
        for x in a['wire']:
            key=x['id']
            assert key not in seen
            seen.add(key)
            name=a['folder']+'/'+x['file']
            if tag not in ('V01','R1'):name='runs/'+name
            assert name in files,name
            assert sum(k.endswith('/'+key+'.wire') for k in files)==1
            assert sum(k.endswith('/'+key+'.response') for k in files)==1
            if not x['received']:missed.append(tag)
            if x['error']:errors.append(tag)
        if 'layers' in a:
            assert a['layers']['trial']==a['folder']
            terms[tag]=(a['layers']['registered'],a.get('termination'))
            if 'window' in a:
                t,u,_=a['window']
                assert abs(u-a['solves']*.001)<1e-8 and abs(t-a['layers']['physical']['decision_end_s'])<1e-8
    assert len(seen)==78
    a=ledger['A07']
    assert a['layers']==data('A07.json') and a['layers']['registered']
    assert a['wire'][-1]['images']==ledger['R1']['wire'][0]['images']
    assert a['wire'][-1]['error']=='context limit' and a['termination']=='api_error'
    assert not ledger['H02']['layers']['registered']
    print('requests',len(seen),'no reply',missed,'errors',errors,'physical/terminal',terms)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('requires assertions')
    check(Path(sys.argv[1]))
