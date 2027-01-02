"""Read-only SF261 wire replay, comparison and original upstream tests."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from . import reference_tests as ref
from .approach_review import check,run_dir,lines,sealed
from .archived_reads import audit
from .prefix_layout import project,LABEL,split_header,digest


def compare():
    d=run_dir('SF261')
    fixed=sealed(d,Path('rua_r08f/F261'))
    events=lines(fixed(next(d.glob('?'*32+'.jsonl')).name))
    deliveries=[e for e in events if e['kind']=='delivery' and e['accepted_response']]
    active=[e['turn'] for e in events if e['kind']=='charge']
    old=set()
    new=set()
    rows=[]
    anchor=None
    previous=[]
    for t,delivery in zip(active,deliveries,strict=True):
        raw=fixed(f'{t}.wire').read_bytes()
        check(sha256(raw).hexdigest()==delivery['wire'],'delivery')
        wire=json.loads(raw)
        names=[q['function']['name'] for q in wire['tools']]
        if names!=['workspace']:continue
        w,a=project(wire,anchor)
        check(a and w['tools']==wire['tools'],'method set')
        restored=w['messages'].copy()
        for pos,(at,value) in reversed(list(enumerate(a.indices))):
            check(restored.pop(at+pos)==dict(role='user',content=LABEL+value),'index')
        head,entry=split_header(wire['messages'][0])
        check(head==restored[0] and entry==a.indices[-1][1] and restored[1:]==wire['messages'][1:],
              'changed receipt or view')
        old.add(wire['messages'][0]['content'])
        new.add(head['content'])
        intact=bool(previous and w['messages'][:len(previous)]==previous)
        check(intact==(len(a.indices)>1),'cache anchor')
        rows.append(dict(turn=t,entries=len(a.indices),append_only=intact,
                         original_messages=len(restored),prefix=digest(restored).hex()))
        previous=w['messages']
        anchor=a
    earlier=audit('SF261')
    candidate=audit('SF261',capture_identity=True)
    check(len(rows)+candidate['wires']==len(active),'missing turns')
    return dict(original_headers=len(old),proposed_headers=len(new),notebook=rows,
                previous_duplicates=earlier['entire_exchange_seen'],
                candidate=candidate,scope='Offline. No inference, cache hit, cost saving or motion inferred.')


def probe(root):
    path=root/'PyRUA-Lean'/'src/pyrualean/skydive/duplex_runtime.py'
    source=path.read_text()
    piece=Path(__file__).with_name('upstream').joinpath('prefix_digest.py').read_text()
    check(piece[piece.index('def _messages_prefix_digest'):].strip() in source,'changed digest')
    ref.TESTS['PyRUA-Lean']=['test_skydive_duplex.py','test_hosted_api_opt.py','-k',
        'hysteresis_vision_window or kv_window_drop_only or messages_prefix_digest']
    tests=ref.run(root,'PyRUA-Lean')
    return dict(upstream=tests,original=sha256(path.read_bytes()).hexdigest(),replay=compare())


if __name__=='__main__':
    result=probe(Path(sys.argv[1]).resolve())
    print(json.dumps(result,indent=2))
    if result['upstream']['exit'] or len(result['upstream']['outcomes'])!=4:
        raise SystemExit('incomplete upstream tests')
