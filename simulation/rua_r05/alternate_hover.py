"""S018 unchosen preview under original protections, independent physical world."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.yaw_witness import Body,DuplexSession,check,one,pins,config


def run(root,tag='R05D106'):
    segments={'R05D106':None,'R05D107':2,'R05D108':4,'R05D109':None,'R05D110':None}[tag]
    audit=json.loads(Path('rua_r05/results/S018/audit.json').read_bytes())
    ledger=one(root.glob('?'*32+'.jsonl'))
    check(sha256(ledger.read_bytes()).hexdigest()==audit['input_sha256'][ledger.name],'ledger')
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    ref='p16' if tag=='R05D110' else 'p5'
    rec=one(e['record'] for e in events if e['kind']=='workspace_plan' and e['record']['ref']==ref)
    obs=one(e for e in events if e['kind']=='sample' and e['snapshot_id']==rec['snapshot'])
    trace=Path('evaluation/trace.jsonl')
    check(sha256((root/trace).read_bytes()).hexdigest()==audit['checks']['physical_checkpoint']['result']['input_sha256'][str(trace)],'trace')
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,ref=ref,role='developer',segments=segments),f)
    from r03re_window import DIRECTED
    class Directed(Body):
        worker_flags=(DIRECTED,)
    impl=Directed if tag in ('R05D109','R05D110') else Body
    b=impl(config('R04G',paced=True))
    try:
        s=DuplexSession(b,'conditional')
        try:
            s.source='deterministic'
            s.event('alternate_hover',tag=tag,source=root.name,ref=ref)
            check(s.actor('obs','observe',{})['status']=='read','observe')
            check(s.current()['steps']==obs['state']['steps']==10,'steps')
            check((b.run/trace).read_bytes().splitlines()==(root/trace).read_bytes().splitlines()[:10],'prefix')
            check(all(sha256(b.data[k].tobytes()).hexdigest()==h for k,h in obs['hashes'].items()),'capture')
            p=s.actor('preview','preview_move',rec['args'])
            check(p['status']=='read' and all(p['prediction'][k]==rec['prediction'][k]
                  for k in ('target','peak','samples','end','overlap_location')),'preview')
            s.event('matched_hover_input',steps=10,capture=rec['snapshot'])
            if segments:
                r=s.actor('submit','follow_plan',dict(ref=p['ref'],segments=segments))
            else:
                r=s.actor('submit','execute_plan',dict(ref=p['ref']))
            print(r['status'],r.get('reason'),flush=True)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    run(Path(sys.argv[1]),*sys.argv[2:])
