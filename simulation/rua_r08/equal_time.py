"""Match elapsed physical time and sensor type; keep receipt positions separate."""
from rua_r08.split import records,P,TRACE
from pathlib import Path
import json,sys,math

def compare(p):
    assert (p/TRACE).read_bytes().splitlines()[:126]==(P/TRACE).read_bytes().splitlines()[:126]
    _,ref,_=records(P)
    goal=ref[-1]['cmd']['xyz']
    out=[]
    for root in (P,p):
        _,ops,a=records(root)
        assert ops[-1]['cmd']==ref[-1]['cmd']
        stop=ref[-1]['sim_time']
        at,=[x for x in a if math.isclose(x['time'],stop,rel_tol=0,abs_tol=1e-8)]
        out.append(dict(run=root.name,same_sim_s=stop,same_time_sample=at['index'],
            same_time_tcp_error_mm=1000*math.dist(at['tcp'],goal),last_tcp_error_mm=1000*math.dist(a[-1]['tcp'],goal),
            last_receipt_error_mm=1000*math.dist(ops[-1]['end46']['eef'],goal)))
    return out
if __name__=='__main__':print(json.dumps(compare(Path(sys.argv[1])),indent=2))
