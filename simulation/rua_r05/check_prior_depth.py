"""Regression against archived D102 results, external labels never used at runtime."""
import json, sys
from pathlib import Path
import numpy as np
from rua_r05.prior_depth import compare, packet
from rua_r05.duplex import DuplexSession
from rua_r05.signal_history import check

def audit(root):
    folder=Path(__file__).parent/'results'
    cases=json.loads((folder/'D092/static.json').read_bytes())['cases']
    history=json.loads((folder/'D100/history.json').read_bytes())['cases']
    with np.load(root/'1.npz') as a, np.load(root/'3.npz') as b:
        old,now=packet(a),dict(b)
    xml=root/'actual.xml'
    for case,h in zip(cases,history,strict=True):
        v=case['visible']
        result=DuplexSession.predict_path(xml,now,now['arm_q'],v['target'])
        check(result['peak']==h['now'] and all(result[k]==v[k] for k in ('samples','end','overlap_location')),'current')
        prior=compare(xml,old,now,result['joints'])
        check(all(prior['peak'][k]==h['old'][k] for k in ('palm','finger')),'previous')
        spans=h['old_spans']
        check(prior['first_palm_sample']==(spans[0]['first'] if spans else None),'first')
    print(len(cases),'identical current sample counts, endpoints, overlaps, current peaks, previous peaks and first palm samples')

if __name__=='__main__':
    audit(Path(sys.argv[1]))
