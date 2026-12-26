"""Monitor independent reconstruction of the two quarantined openings."""
import base64
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import numpy as np
from PIL import Image

out=Path(os.environ['R04_OUTPUT'])
pack=out.parent/'I01-R06PACK12'
src=out.parents[1]/'R05M-sources'
def rows(f):
    with f.open('rb') as stream:
        for line in stream:
            yield json.loads(line)

def review(tag):
    d=pack/tag
    root,=[f for f in d.glob('?'*32) if f.is_dir()]
    ledger=list(rows(next(root.glob('?'*32+'.jsonl'))))
    audit=list(rows(root/'control/audit.jsonl'))
    tail=audit[-1]
    dispatch=[x for x in ledger if x['kind']=='dispatch']
    assert [x['execution'] for x in dispatch]==[x['receipt']['execution'] for x in audit if x['receipt']['execution']!='init']
    assert len(set(x['execution'] for x in dispatch))==len(dispatch)
    cmd=dispatch[-1]
    key=cmd['execution']
    ack,=[x for x in ledger if x['kind']=='unverified_ack']
    assert ack['execution']==key and cmd['cmd']==tail['cmd'] and cmd['cmd']['grip']==-1
    assert ack['reported_status']==tail['receipt']['status']=='unknown'
    assert ledger[-1]['locked'] and ledger[-1]['unknown']
    assert not any(x['kind'] in ('dispatch','effect','execution','authorized') for x in ledger[ledger.index(ack):])
    issued=[x for x in rows(root/'clock.jsonl') if x['kind']=='input' and x['step']>tail['start']]
    assert [x['step'] for x in issued]==list(range(tail['start']+1,tail['end']+1))
    assert cmd['wall_ns']<=issued[0]['ns']<=issued[-1]['ns']<=ack['wall_ns']
    seq=[]
    for x in rows(root/'evaluation/a11.jsonl'):
        if x['key'][0]!=key:continue
        obj=x['objects']['21']
        sides=sorted({(g-14)//2 for g,b,ok in x['fingers'] if ok and b==21})
        i=len(seq)
        assert x['index']==[i//25+1,i%25+1] or (x['terminal'] and x['index']==[len(issued),26])
        assert abs(x['time']-(tail['start']*.05+.002*i))<1e-8
        assert x['action']=='release'
        seq.append(dict(index=x['index'],t=x['time'],table=1 in obj['links'],sides=sides,
                        z_mm=obj['xyz'][2]*1000,gap_mm=obj['clearance']*1000,error=x['error'],
                        reported=x['facts'],terminal=x['terminal']))
    assert len(seq)==25*len(issued)+1 and seq[-1]['terminal']
    first=next(x for x in seq if x['error'])
    assert first['index']==tail['receipt']['first']['sample'] and first['error']==ack['reported_first']
    missing=[x for x in seq if not x['table']]
    after=next((x for x in seq if x['t']>first['t'] and x['table']),None)
    pre=[x for x in ledger if x['kind']=='preflight']
    tokens=0
    post=[]
    for i,v in enumerate(pre,1):
        raw=(root/f'{i}.wire').read_bytes()
        assert i==v['turn'] and sha256(raw).hexdigest()==v['wire']
        reply=json.loads((root/f'{i}.response').read_bytes())
        usage=reply['usage']
        assert usage['prompt_tokens']==v['flat']
        tokens+=usage['total_tokens']
        if v['wall_ns']>ack['wall_ns']:
            post.append([i,key.encode() in raw])
    result=dict(run=root.name,requests=len(pre),tokens=tokens,dispatches=len(dispatch),
                last=cmd,ack=ack,post_id_visible=post,input_steps=[x['step'] for x in issued],
                last_input_sim=issued[-1]['sim'],missing_indices=[x['index'] for x in missing],
                first=first,recontact=after,final=seq[-1],samples=seq)
    if tag=='R06S001':
        m=json.loads(raw)['messages']
        ref=json.loads(m[-2]['content'])['source']
        frame=src/tag/'r05-frame-645.npz'
        assert ref['run']==root.name and ref['evidence']=='sha256:'+sha256(frame.read_bytes()).hexdigest()
        assert cmd['wall_ns']<ref['capture_ns']<issued[-1]['ns']<ack['wall_ns']<ref['received_ns']<pre[-1]['wall_ns']
        with np.load(frame,allow_pickle=False) as npz:
            for name,item in zip(['agentview','robot0_eye_in_hand'],m[-1]['content'][1:],strict=True):
                b=base64.b64decode(item['image_url']['url'].split(',')[1],validate=True)
                np.testing.assert_array_equal(np.asarray(Image.open(io.BytesIO(b)).convert('RGB')),npz[name])
        result['historical_source']=ref
        result['sim_age_s']=seq[-1]['t']-ref['sim_s']
        result['arrival_after_ack_s']=(ref['received_ns']-ack['wall_ns'])/1e9
    (out/(tag+'.json')).write_text(json.dumps(result,indent=2))
    print(tag,tokens,len(dispatch),cmd['cmd'],first['index'],len(missing),seq[-1]['sides'],post,flush=True)
    return root

def compare(tag,root):
    cwd=src/'04cd44bb/simulation'
    for module,expected in [('quarantine','quarantine.json'),('check_tail','controls.txt'),('behavior','behavior.json')]:
        args=[sys.executable,'-m','rua_r06.'+module,str(root)]
        if module=='quarantine':
            args.append(str(root.parent/(tag+('-shadow2.jsonl' if tag=='R06S001' else '-shadow.jsonl'))))
        raw=subprocess.check_output(args,cwd=cwd,env=dict(os.environ,PYTHONPATH=str(cwd)))
        assert raw==(cwd/'rua_r06/results'/tag/expected).read_bytes()
        print(tag,expected,'same',flush=True)

if __name__=="__main__":
    roots={tag:review(tag) for tag in ['R06S001','R06S002']}
    for tag,root in roots.items():compare(tag,root)
