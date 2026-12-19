"""Read-only load time series, keys aligned with increment-start geometry."""
import json, gzip, hashlib, sys
from pathlib import Path
from r03f_alignment import pair
from rua_f.loads import channels
if not __debug__:raise RuntimeError('enable assertions')


def audit(tag):
    p=Path('r03c_data')/tag
    files=json.loads((p/'files.json').read_bytes())
    def verified(key,name):
        b=(p/name).read_bytes()
        raw=gzip.decompress(b)
        assert hashlib.sha256(b if key.endswith('.gz') else raw).hexdigest()==files[key]
        return map(json.loads,raw.splitlines())
    a=verified('evaluation/a11.jsonl','a11.jsonl.gz')
    b=verified('evaluation/loads.jsonl.gz','evaluation/loads.jsonl.gz')
    parts={}
    for x,y in zip((r for r in a if not r['terminal']),b,strict=True):
        if x['action']!='release':continue
        pair(x,y)
        seg=parts.setdefault(x['key'][0],[])
        if seg:
            assert seg[-1]['post']==y['solve_s']
        h,t,o,c=channels(y,[0,0,1]).tolist()
        assert [h,t,o]==y['solve_z_N'][:3]
        seg.append(dict(start=y['solve_s'],post=y['post_s'],hand=h,table=t,other=o,compression=c,
                        weight=y['weight_N'],balanced_error=y['balance_N'],err=x['error'],
                        table_link=1 in x['objects']['19']['links'],flag=x['facts']['supported'],
                        fingers=len(x['fingers']),gap_mm=x['objects']['19']['clearance']*1000))
    for key,s in parts.items():
        def first(label):
            return next((i for i,x in enumerate(s) if not x[label]),None)
        alarm=next((i for i,x in enumerate(s) if x['err']),None)
        print(json.dumps(dict(tag=tag,release=key,n=len(s),first_zero_table=first('table'),
              first_unlinked=first('table_link'),first_no_finger=first('fingers'),alarm=alarm,
              unlinked_with_true_flag=sum(x['flag'] and not x['table_link'] for x in s),
              max_abs_balance_N=max(abs(x['balanced_error']) for x in s),
              at_start=s[0],before_alarm=s[alarm-1] if alarm else None,
              at_alarm=s[alarm] if alarm is not None else None,last=s[-1]),allow_nan=False))


for tag in sys.argv[1:]:
    audit(tag)
