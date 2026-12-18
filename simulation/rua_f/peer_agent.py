"""From simulation/, use git archive REV r03c_data/FS06 ... into ROOT."""
import gzip,hashlib,json,re,subprocess,sys
from functools import lru_cache
from pathlib import Path
if not __debug__:raise RuntimeError('assertions needed')


@lru_cache(None)
def img(rev,digest):
    return subprocess.check_output(['git','show',rev+':simulation/r03c_data/'+digest+'.b64'])


def audit(p,rev):
    files=json.loads((p/'files.json').read_bytes())
    excluded=[]
    for key,h in files.items():
        f=p/key
        if key.endswith('.wire'):
            b=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:img(rev,m[1].decode()),(p/(key+'.refs')).read_bytes())
        elif f.exists():b=f.read_bytes()
        elif (p/(f.name+'.gz')).exists():b=gzip.decompress((p/(f.name+'.gz')).read_bytes())
        else:excluded.append(key);continue
        assert hashlib.sha256(b).hexdigest()==h,key
    def rows(f):return list(map(json.loads,f.read_bytes().splitlines()))
    log=rows(next(p.glob('?'*32+'.jsonl')))
    dispatch=[e for e in log if e['kind']=='dispatch']
    ctrl=rows(p/'control/audit.jsonl')
    assert len(dispatch)+1==len(ctrl)
    for cmd,y in zip(dispatch,ctrl[1:]):
        assert cmd['execution']==y['receipt']['execution'] and cmd['cmd']==y['cmd']
    n=len(rows(p/'evaluation/trace.jsonl'))
    raw=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    assert sum(not r['terminal'] for r in raw)==25*n==sum(x['scans'] for x in ctrl)
    rr=raw[next(i for i,r in enumerate(raw) if r['terminal']):]
    def air(r):return not r['objects']['19']['links'] and {g>=16 for g,j,ok in r['fingers'] if ok and j==19 and g in range(14,18)}=={True,False}
    def z(r):return r['objects']['19']['xyz'][2]
    tokens=0
    tools=[]
    for i in range(1,len(list(p.glob('*.response')))+1):
        res=json.loads((p/f'{i}.response').read_bytes())
        tokens+=res['usage']['total_tokens']
        msg=res['choices'][0]['message']
        for call in msg.get('tool_calls') or []:
            rc,=[e for e in log if e['kind']=='receipt' and e['call_id']==call['id']]
            tools.append((call['function']['name'],rc['result'].get('status'),rc['result'].get('reason'),
                any(e['kind']=='delivery' and call['id'] in e['receipt_ids'] and e['accepted_response'] for e in log)))
    assert tokens==[e['spent'] for e in log if e['kind']=='charge'][-1]
    assert log[-1]['kind']=='end'
    return dict(id=p.name,rev=rev,hashed=len(files)-len(excluded),excluded=excluded,steps=n,
        segments=[x['receipt']['steps'] for x in ctrl],tokens=tokens,tools=tools,
        peak_bilateral_clear_mm=max([1000*(z(r)-z(rr[0])) for r in rr if air(r)],default=None),
        end_bilateral_clear=air(rr[-1]),end_dz_mm=1000*(z(rr[-1])-z(rr[0])),
        final=msg['content'],locked=log[-1]['locked'],unknown=log[-1]['unknown'])


if __name__=='__main__':
    print(json.dumps([audit(Path(sys.argv[1])/tag,sys.argv[2]) for tag in sys.argv[3:]],indent=2))
