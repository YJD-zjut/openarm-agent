"""Only post-run: distinguish images actually delivered, lift and subsequent horizontal motion."""
import json,gzip,sys,math
from r03f_evidence import root,events
from r01_a11_score import SIDE
from r04a_pair_audit import review


def inspect(tag):
    d=root/tag
    ledger=review(tag)
    log=events(tag)
    manifest=json.loads((d/'files.json').read_bytes())
    accepted={e['wire'] for e in log if e['kind']=='delivery' and e['accepted_response']}
    snapshots={e['snapshot']:e['steps'] for e in log if e['kind']=='observation'}
    delivery={}
    for n in range(1,ledger['resources']['wires']+1):
        if manifest[f'{n}.wire'] not in accepted:continue
        wire=json.loads((d/f'{n}.wire.refs').read_bytes())
        for msg in wire['messages']:
            parts=msg.get('content')
            if not isinstance(parts,list) or not parts:continue
            try:sid=json.loads(parts[0]['text'])['snapshot']['snapshot_id']
            except (ValueError,KeyError,TypeError):continue
            images=[p['image_url']['url'].split(',')[1] for p in parts if p['type']=='image_url']
            if len(images)!=2:continue
            assert sid in snapshots
            q=delivery.setdefault(sid,dict(step=snapshots[sid],images=images,turns=[]))
            assert q['images']==images
            q['turns'].append(n)
    assert gzip.decompress((d/'boundary.jsonl.gz').read_bytes())==(d/'control/audit.jsonl').read_bytes()
    cmds=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    rows=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    end=[s for s in rows if s['terminal']]
    def obj(s):return s['objects']['19']
    def held(s):return not obj(s)['links'] and {SIDE[g] for g,b,ok in s['fingers'] if b==19 and ok}=={0,1}
    base=obj(end[0])['xyz'][2]
    def high(s):return held(s) and obj(s)['xyz'][2]-base>.03
    segments=[]
    origin=None
    for c,s in zip(cmds,end,strict=True):
        assert abs(c['end']*.05-s['time'])<1e-7
        xyz=obj(s)['xyz']
        segments.append(dict(step=c['end'],xyz=xyz,cmd=c['cmd'],held=held(s),
                    rise_mm=1000*(xyz[2]-base),status=c['receipt']['status'],error=c['error']))
        if origin is None and high(s):origin=(c['end'],xyz)
    assert end[-1]['time']>0 and cmds[-1]['end']==ledger['resources']['steps']
    outcome=None
    if origin:
        step,x=origin
        after=[r for r in rows if r['time']>=step*.05-1e-8]
        outcome=dict(reference_step=step,delta_mm=[1000*(b-a) for a,b in zip(x,obj(end[-1])['xyz'])],
                     held_high_all=all(high(r) for r in after),post_lift_images=[i for i in delivery if delivery[i]['step']>=step])
    return dict(ledger,delivered=delivery,segments=segments,first_high_boundary=outcome,
                any_high_sample=any(high(r) for r in rows),peak_rise_mm=max(obj(r)['xyz'][2]-base for r in rows)*1000)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    trials=[inspect(k) for k in sys.argv[1:]]
    for t in trials:
        assert all(t[k]==trials[0][k] for k in ('task','images'))
    print(json.dumps(trials,indent=2,ensure_ascii=False))
