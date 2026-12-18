"""Describe only the witnessed portion of a transfer. Never extrapolate past unknown."""
import json,gzip,sys,math
from r03f_evidence import root,events

def describe(tag):
    log=events(tag)
    d=root/tag
    rows=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    cmd=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    for c in cmd:
        if not (c['cmd'] or {}).get('until_support'):continue
        r=c['receipt']
        ex=r['execution']
        x=[a for a in rows if a['key'][0]==ex and not a['terminal']]
        if not x:raise ValueError('unlinked')
        touch=next((i for i,a in enumerate(x) if a['objects']['19']['links']),None)
        err=next((i for i,a in enumerate(x) if a['error']),None)
        if r['first']:
            assert err is not None and x[err]['index']==r['first']['sample']
        print(tag,'samples',len(x),'first contact and first diagnostic (zero-based)',touch,err,
              'error',r['first'],'min signed gap mm',round(min(a['objects']['19']['clearance'] for a in x)*1000,4))
        if touch is not None and touch>0:
            o=lambda j:x[j]['objects']['19']['xyz']
            print('vertical object velocity into contact mm/s',round((o(touch)[2]-o(touch-1)[2])*500000,2))
if __name__=='__main__':
    for tag in sys.argv[1:]:describe(tag)
