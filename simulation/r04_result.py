"""Independent R04-03/05 readout. Does not dispatch."""
import json, gzip, sys, math
from pathlib import Path
from hashlib import sha256
from r03f_evidence import events,root
from r03g_ledger import audit
from r01_a11_score import SIDE


def rows(p):
    return list(map(json.loads,p.read_bytes().splitlines()))


def duplex(tag):
    d=root/tag
    meta=audit(tag,False)
    log=events(tag)
    consume,=[e for e in log if e['kind']=='consume_review']
    packet=consume['packet']
    capture=packet['source']['capture_ns']
    boundary=consume['boundary_ns']
    clocks=rows(d/'clock.jsonl')
    def t(kind,n):
        at,=[e['ns'] for e in clocks if e['kind']==kind and e['step']==n]
        return at
    n=consume['step']
    end=meta['steps']
    assert t('sample',19)<capture<=t('sample',20)<=packet['source']['received_ns']<=packet['send_ns']<=packet['response_ns']<=packet['ready_ns']<=consume['ns']
    assert t('sample',81)<=boundary<=consume['ns']
    assert packet['source']['evidence']=='sha256:'+json.loads((d/'files.json').read_bytes())['frame-20.npz']
    assert packet['source']['run']==Path(meta['run']).name
    term=[r for r in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if r['terminal']]
    ends=[a['end'] for a in rows(d/'control/audit.jsonl')]
    assert len(ends)==len(term) and ends[-1]==end
    start=term[ends.index(n)]
    final=term[-1]
    def obj(x,b='19'):return x['objects'][b]['xyz']
    dx=(obj(final)[0]-obj(start)[0])*1000
    def held(x):
        return {SIDE[g] for g,b,ok in x['fingers'] if ok and b==19}=={0,1} and not x['objects']['19']['links']
    data=dict(tag=tag,mode=consume['mode'],tokens=meta['tokens'],first=consume['prior'],second=packet['call'],
              first_wire=sha256((d/'1.wire.refs').read_bytes()).hexdigest(),
              second_wire=sha256((d/'2.wire.refs').read_bytes()).hexdigest(),
              request_ms=(packet['response_ns']-packet['send_ns'])/1e6,
              ready_vs_81_ms=(packet['ready_ns']-boundary)/1e6,
              ready_vs_sample81_ms=(packet['ready_ns']-t('sample',81))/1e6,
              send_vs_81_ms=(packet['send_ns']-t('sample',81))/1e6,
              capture_to_read_ms=(packet['source']['received_ns']-capture)/1e6,
              command_input_ms=(t('input',n+1)-capture)/1e6 if end>n else None,
              wait_steps=n-81,step=end,shift_steps=end-n,dx_mm=dx,
              goal_error_mm=dx-(30 if int(tag[-2:]) in (11,12,13,31,32,33) else -30) if end>n else None,
              opposed_air=[held(start),held(final)],neighbor_change_mm=1000*math.dist(obj(term[0],'21'),obj(final,'21')),
              lock=log[-1]['locked'],unknown=log[-1]['unknown'])
    return data


if __name__=='__main__':
    print(json.dumps([duplex(t) for t in sys.argv[1:]],indent=2,allow_nan=False))
