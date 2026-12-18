"""C16 read-only paired audit. No simulation imports."""
import json,gzip
from pathlib import Path
def read(k):
    p=Path('r03c_data')/k
    trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
    audit=json.loads((p/'control/audit.jsonl').read_bytes().splitlines()[-1])
    assert audit['start']==55 and len(trace)>=56
    sub=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))[-len(audit['samples']):]
    assert sub[0]['index']==[1,1] and sub[-1]['terminal']
    return trace,sub,dict(audit['receipt'],error=audit['error'])
def compare():
    ref,ref_sub,_=read('C15')
    for k in ['C15','C16-open','C16-current_state','C16-last_target']:
        trace,sub,r=read(k)
        assert trace[:55]==ref[:55] and sub[0]['tcp']==ref_sub[0]['tcp']
        u=[json.loads(l)['u'] for l in trace[55:57]]
        first=r['first']
        print(k,r['status'],r['error'],first,'z_control', [v[2] for v in u], 'jaw',[v[6] for v in u],
              'arm_equal',all(v[:6]==json.loads(l)['u'][:6] for v,l in zip(u,ref[55:57])),
              'z_mm', [round(1000*sub[i]['tcp'][2],4) for i in (0,25,40,49) if i<len(sub)-1],
              'tail_contact',bool(sub[-1]['fingers']))
if __name__=='__main__':compare()
