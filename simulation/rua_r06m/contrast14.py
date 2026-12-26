"""Monitor's independent readonly S014/D006 sample, identity and cost reconciliation."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import tarfile

OUT=Path(os.environ['R04_OUTPUT'])
SRC=OUT.parents[1]/'R05M-sources'

def load(tag):
    folder=SRC/tag
    lines=(folder/'originals.sha256').read_text().splitlines()
    manifest={}
    for line in lines:
        digest,name=line.split(None,1)
        assert name not in manifest
        manifest[name]=digest
    archive=folder/'subset.tar.xz'
    assert sha256(archive.read_bytes()).hexdigest()==(folder/'subset.sha256').read_text().split()[0]
    content={}
    with tarfile.open(archive) as t:
        for m in t:
            assert m.isfile() and m.name not in content and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
            raw=t.extractfile(m).read()
            assert sha256(raw).hexdigest()==manifest[m.name]
            content[m.name]=raw
    root,=[n.split('/')[0] for n in content if n.endswith('/control/audit.jsonl')]
    def rows(name):return list(map(json.loads,content[root+'/'+name].splitlines()))
    ledger,=[n for n in content if n.startswith(root+'/') and len(Path(n).stem)==32 and n.endswith('.jsonl')]
    log=list(map(json.loads,content[ledger].splitlines()))
    assert len({r['id'] for r in log})==len(log)
    ops=rows('control/audit.jsonl');points=rows('evaluation/a11.jsonl')
    assert len(set((tuple(p['key']),tuple(p['index'])) for p in points))==len(points)
    assert all(a['time']<=b['time'] for a,b in zip(points,points[1:]))
    for op in ops:
        assert op['end']-op['start']==op['receipt']['steps']
        assert op['scans']==op['receipt']['steps']*25 and op['width']==25
        assert op['samples'][:op['scans']]==[s for s in op['samples'] if s[1]<=25]
        assert [(s[0],s[1]) for s in op['samples'] if s[1]<=25]==[
            (step,sub) for step in range(1,op['receipt']['steps']+1) for sub in range(1,26)]
    return dict(tag=tag,run=root,content=content,log=log,ops=ops,points=points,
                integrity=dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(),members=len(content),manifest=len(manifest)))

def same_control(a,b):
    return {k:o[k] for k in ('action','cmd','start','end','samples','end46') if k in (o:=a)}=={
        k:b[k] for k in ('action','cmd','start','end','samples','end46') if k in b}

def main():
    s,d=map(load,('R06S014','R06D006'));a,b=s['points'],d['points'];ops=s['ops'];other=d['ops']
    assert len(a)==2332 and len(a)<len(b)
    physical=('time','objects','fingers','pairs','tcp','basis','pads','action')
    assert all(x[k]==y[k] for x,y in zip(a,b) for k in physical)
    assert all(x['ctrl']==y['ctrl'] for x,y in zip(a[:-1],b))
    assert a[-1]['terminal'] and not b[len(a)-1]['terminal']
    assert len(ops)==7 and len(other)==8 and all(same_control(x,y) for x,y in zip(ops[:-1],other[:-2]))
    assert dict(ops[-1]['cmd'],release_continuity='supported_open')==other[-2]['cmd']
    assert ops[-1]['cmd']['release_continuity']=='hand_or_table'
    assert other[-2]['receipt']['status']==other[-1]['receipt']['status']=='segment_finished'
    log=s['log'];dispatch=[r for r in log if r['kind']=='dispatch']
    assert [r['execution'] for r in dispatch]==[o['receipt']['execution'] for o in ops[1:]]
    assert [r['cmd'] for r in dispatch]==[o['cmd'] for o in ops[1:]]
    for event in dispatch:
        execution,=[r for r in log if r['id']==event['execution'] and r['kind']=='execution']
        auth,=[r for r in log if r['kind']=='authorized' and r['decision']==execution['decision']]
        decision,=[r for r in log if r['id']==execution['decision'] and r['kind']=='decision']
        assert log.index(decision)<log.index(auth)<log.index(execution)<log.index(event)
    unknown=ops[-1]['receipt']['execution']
    tail=[p for p in a if p['key'][0]==unknown]
    first=next(p for p in tail if p['error'])
    assert first['index']==ops[-1]['receipt']['first']['sample']==[6,10]
    assert len(tail)==151 and tail[-1]['terminal'] and ops[-1]['receipt']['status']=='unknown'
    assert log[-1]['unknown'] and log[-1]['locked']
    assert not [r for r in log[log.index(dispatch[-1])+1:] if r['kind']=='dispatch']
    assert not [r for r in log if r['kind']=='effect' and r['execution']==unknown]
    old=json.loads((SRC/'R06S014/quarantine.json').read_bytes())
    new=json.loads((SRC/'R06S014/objects-v2.json').read_bytes())
    assert len(old['raw_samples'])==len(new['raw_samples'])==len(tail)
    for x,y,p in zip(old['raw_samples'],new['raw_samples'],tail):
        assert x['index']==y['index']==p['index'] and x['t']==y['t']==p['time']
        assert x['clearance']==p['objects']['21']['clearance'] and x['links']==p['objects']['21']['links']
        assert y['objects']=={key:{k:v[k] for k in ('clearance','links')} for key,v in p['objects'].items()}
    ids={p[1] for p in first['fingers']}
    assert ids=={19} and not first['objects']['19']['links'] and 1 in first['objects']['21']['links']
    assert first['objects']['19']['clearance']>0 and first['objects']['21']['clearance']<0
    root=s['run'];content=s['content'];requests=[];cost=0
    pres=[r for r in log if r['kind']=='preflight'];delivered=[r for r in log if r['kind']=='delivery']
    assert len(pres)==len(delivered)==16
    for turn in range(1,17):
        raw=content[root+'/'+str(turn)+'.wire'];wire=json.loads(raw)
        reply=json.loads(content[root+'/'+str(turn)+'.response'])
        pre,=[r for r in pres if r['turn']==turn]
        assert sha256(raw).hexdigest()==pre['wire']
        delivery,=[r for r in delivered if r['wire']==pre['wire']]
        assert delivery['accepted_response']
        calls=reply['choices'][0]['message'].get('tool_calls') or []
        offered={t['function']['name'] for t in wire['tools']}
        assert all(c['function']['name'] in offered for c in calls)
        usage=reply['usage'];assert usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens']
        cost+=usage['total_tokens']
        requests.append(dict(turn=turn,wire_sha256=sha256(raw).hexdigest(),usage=usage,
                             tools=[c['function']['name'] for c in calls],
                             public_content=reply['choices'][0]['message'].get('content')))
    opinion=json.loads(content[root+'/r06-opinion/1.response'])
    opinion_cost=opinion['usage']['total_tokens']
    assert cost==307129 and opinion_cost==1056
    assert 'observe' in requests[9]['tools'] and 'now red' in requests[10]['public_content']
    release=[p for p in b if p['key'][0]==other[-2]['receipt']['execution']]
    settled=b[b.index(release[-1]):]
    assert release[-1]['terminal']
    assert all(1 in p['objects']['19']['links'] and not p['fingers'] for p in settled)
    start=next(p for p in a if p['terminal'])
    def pos(p):return p['objects']['19']['xyz']
    high=next(p for p in a if p['objects']['19']['clearance']>.03 and len({int(f[0]>=16) for f in p['fingers'] if f[1]==19 and f[2]})==2)
    prefix=[p for p in a if p['key'][0]!=unknown]
    report=dict(integrity=[s['integrity'],d['integrity']],shared_samples=len(a),shared_control_samples=len(a)-1,
       confirmed_prefix_steps=ops[-2]['end'],full_qpos_equality='Not independently verifiable: physics.npz not supplied in these portable archives.',
       requests=requests,total_main_tokens=cost,opinion_tokens=opinion_cost,
       same_control_except_release=True,first_error=dict(index=first['index'],time=first['time'],
           finger_objects=sorted(ids),target19=first['objects']['19'],neighbor21=first['objects']['21']),
       old_target_summary_wrong=True,all_151_new_per_object_summaries_match_raw=True,
       original_unknown_retained=True,subsequent_dispatches=0,physical_stop=None,
       observed_target_table_return_after_error=next(p['time'] for p in tail if p['time']>first['time'] and 1 in p['objects']['19']['links']),
       alternative_no_finger_table_s=settled[-1]['time']-settled[0]['time'],
       alternative_withdrawal_mm=1000*math.dist(settled[0]['tcp'],settled[-1]['tcp']),
       original_prefix_net_y_mm=1000*(pos(prefix[-1])[1]-pos(start)[1]),
       original_prefix_y_after_first30mm_clearance_mm=1000*(pos(prefix[-1])[1]-pos(high)[1]),
       scope='Independent archived records only. No model calls or physics. Developer alternative is not autonomous recovery. Strict old scoring unchanged; diagonal task interpretation pending human reality check.')
    (OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:report[k] for k in ('shared_samples','total_main_tokens','opinion_tokens','alternative_withdrawal_mm','original_prefix_net_y_mm','original_prefix_y_after_first30mm_clearance_mm')}))

if __name__=='__main__':main()
