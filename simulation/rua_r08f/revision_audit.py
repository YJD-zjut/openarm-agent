"""No model or physical writes. Verify what actually crossed each boundary."""
import base64
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import gzip
import numpy as np
from PIL import Image
from rua_r06.watch import render,caption
from rua_r07c.physical import physical
from rua_r08f.ledger import stream,export,digest
from rua_r08f.revision import CASES,AFTER_FIRST,AFTER_LAST,BASELINE,LIGHT,TOOLS,proposal,inputs,revision,usage
from rua_r08f.transfer import check,source,read,lines,panda,TRACE,LOAD


def one(events,kind,**keys):
    row,=[e for e in events if e['kind']==kind and all(e.get(k)==v for k,v in keys.items())]
    return row


def unpack(msg):
    return [np.array(Image.open(io.BytesIO(base64.b64decode(p['image_url']['url'].split(',')[1],validate=True))))
            for p in msg['content'] if p['type']=='image_url']


def get_root(tag):
    j=Path('runs/r08-jobs/R08'+tag)
    return j,Path('runs')/Path((j/'log').read_text().splitlines()[0]).name


def audit(tag,write=False):
    j,p=get_root(tag)
    meta=Path('runs/g-attempt-R08'+tag)
    m=json.loads(meta.read_text())
    check(m['tag']==tag and m['signal']==CASES[tag] and m['scene']=='R07W','source')
    folder=p/'conditional'
    ev,ops=read(p)
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'],'unsealed')
    linked=panda(ev,ops)
    frozen,index,ref=source('F008')
    check(m['parent']==frozen.name and digest(p/'actual.xml')==digest(frozen/'actual.xml'),'scene')
    for a,b in zip(ops[1:5],ref[1:5]):
        check(a['cmd']==b['cmd'] and a['end']==b['end'] and not a['error'] and not a['errors'],'matched command')
    trace=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(len(trace)>=81 and trace[:81]==(frozen/TRACE).read_bytes().splitlines(keepends=True)[:81],'prefix')
    counts={}
    for slot,key in [(19,LOAD),(21,'evaluation/loads-21.jsonl.gz')]:
        with gzip.open(p/key) as f:loads=list(map(json.loads,f))
        check(len(loads)==25*len(trace) and all(v['target']==str(slot) and abs(v['post_s']-(i+1)*.002)<1e-8
                for i,v in enumerate(loads)),'load coverage')
        counts[slot]=len(loads)
    first=one(ev,'conditional_proposal')
    review=one(ev,'conditional_review')
    request=index[index[ref[4]['receipt']['execution']]['decision']]['intent']
    state=next(x for x in ev if x['kind']=='sample' and x['state']['steps']==63)
    motion=one(ev,'conditional_motion')
    check(motion['execution']==ops[4]['receipt']['execution'] and (motion['start'],motion['end'])==(63,81),'timing')
    src=review['source']
    step=src['step']
    check(src['run']==p.name and src['body']=='Panda' and motion['stages'][0]['step']==step and
          63<step<=81 and src['evidence']=='sha256:'+digest(p/f'r05-frame-{step}.npz'),'camera')
    events=[]
    wires=[]
    total=Counter()
    answers=[]
    for i,e in enumerate([first,review],1):
        x=json.loads((folder/f'events-{i}.json').read_bytes())
        pre,sent,end,charge=x
        check([y['kind'] for y in x]==['preflight','stream_send','stream_end','charge'] and
              all(y['turn']==i for y in x),'seal order')
        resp=folder/f'{i}.response'
        w=folder/f'{i}.wire'
        wire=json.loads(w.read_bytes())
        result=json.loads(resp.read_bytes())
        z=proposal(result['choices'][0])
        check((list(z) if z else None)==e['call'] and charge['status']==200 and
              e['raw']==digest(resp) and pre['wire']==digest(w) and e['usage']==result['usage'],'source wire')
        check(pre['spent']==total['total_tokens'] and usage(pre['expected'],result,output_limit=wire['max_tokens'])
              ==charge['spent']-pre['spent'] and end['collected_ns']<=charge['wall_ns']<=e['ready_ns'],'meter')
        total.update({k:v for k,v in result['usage'].items() if type(v)==int})
        answers.append(result['choices'][0]['message'].get('content'))
        events+=x
        wires.append(wire)
    st=stream(folder,events)
    check(len(st)==2 and len(list(folder.glob('*.response')))==2,'complete')
    older=wires[0]['messages'][2]
    for name,rgb in zip(('agentview','robot0_eye_in_hand'),unpack(older)):
        check(sha256(rgb.tobytes()).hexdigest()==state['hashes'][name],'initial pixels')
    check(len(unpack(older))==2 and wires[0]['messages']==inputs(state['state'],older,request['args']),'proposal prompt')
    image=render(p,src)
    image['content'][0]['text']=caption(src)+image['content'][0]['text']
    check(wires[1]['messages']==revision(wires[0]['messages'],first['call'],image),'actual frame to request')
    levels=['low','none' if tag in LIGHT else 'low']
    check([x['reasoning_effort'] for x in wires]==levels and
          all(x['model']=='qwen4' and x['tools']==TOOLS and x['temperature']==0 and x['stream']
              for x in wires),'model')
    clock=lines(p/'clock.jsonl')
    pub=one(clock,'publish',step=step)['ns']
    control=[c['ns'] for c in clock if c['kind']=='input' and 63<c['step']<=81]
    stop=one(clock,'sample',step=81)['ns']
    lift=one(ev,'dispatch',execution=motion['execution'])
    res=one(ev,'runtime_call',cid='prefix-3',stage='returned')
    check(first['ready_ns']<=lift['wall_ns']<=min(control)<=src['capture_ns']<=pub<=src['received_ns']<=
          review['starting_ns']<=sent['send_ns'],'new evidence chronology')
    check(res['receipt']=='motion_completed' and res['execution']==motion['execution'] and
          max(control)<=stop<=res['host_ns']<=motion['returned_ns'],'return')
    if tag in AFTER_FIRST|AFTER_LAST:
        check(src['received_ns']>=motion['returned_ns'],'serial')
    if first['call']:
        withdrawn=one(ev,'runtime_call',cid=first['call'][0],stage='withdrawn')
        check(not any(k.get('cid')==first['call'][0] and k['kind'] in ('g2_intent','runtime_call')
                      and k.get('stage')!='withdrawn' for k in ev),'draft was dispatched')
    commit=None
    if review['call']:
        cid,name,args=review['call']
        c=one(ev,'runtime_call',cid=cid,stage='committed')
        intent=one(ev,'g2_intent',cid=cid)
        result=one(ev,'runtime_call',cid=cid,stage='returned')
        check(c['run']==p.name and c['origin']=='native' and c['tool']==name==intent['tool'] and
              c['args_sha']==sha256(json.dumps(args,sort_keys=True,allow_nan=False).encode()).hexdigest() and
              args==intent['args'] and intent['source']=='self' and c['host_ns']>=max(review['ready_ns'],motion['returned_ns']),'commit')
        if first['call']:check(c['host_ns']>=withdrawn['host_ns'],'two active intents')
        commit=dict(time_ns=c['host_ns'],status=result['receipt'],call=review['call'])
        if result['execution']:
            dispatch=one(ev,'dispatch',execution=result['execution'])
            k=linked[dispatch['execution']]
            check(len(ops)==6 and k['call_id']==cid and k['source']=='self' and k['native']['args']==args,'execution')
            first_input=one(clock,'input',step=82)['ns']
            check(c['host_ns']<=dispatch['wall_ns']<=first_input<=result['host_ns'],'time of effect')
            commit.update(dispatch_ns=dispatch['wall_ns'],first_input_ns=first_input,execution=dispatch['execution'])
    check(len(ops)==(6 if commit and commit.get('execution') else 5),'no extra operation')
    elapsed=(ev[-1]['wall_ns']-next(x['wall_ns'] for x in ev if 'wall_ns' in x))/1e9
    masked=json.loads((folder/'2.wire').read_bytes())
    masked['messages'][-1]['content']=masked['messages'][-1]['content'][:1]
    control_times=dict(capture_ns=src['capture_ns'],publish_ns=pub,read_ns=src['received_ns'],
        wire_send_ns=sent['send_ns'],first_token_received_ns=end['first_token_ns'],
        completed_ns=end['completed_ns'],ready_ns=review['ready_ns'],first_input_ns=min(control),
        last_input_ns=max(control),last_lift_sample_ns=stop,lift_return_ns=motion['returned_ns'],
        input_count_after_send=sum(sent['send_ns']<v<review['ready_ns'] for v in control),
        first_token_minus_last_sample_ms=(end['first_token_ns']-stop)/1e6,
        ready_minus_last_sample_ms=(review['ready_ns']-stop)/1e6)
    out=dict(code=m['code'],run=p.name,signal=m['signal'],steps=len(trace),prefix_steps=81,
        prefix=sha256(b''.join(trace[:81])).hexdigest(),proposed=first['call'],review=review['call'],answers=answers,
        first_wire=digest(folder/'1.wire'),second_wire=digest(folder/'2.wire'),
        second_without_images=sha256(json.dumps(masked).encode()).hexdigest(),step=step,times=control_times,
        commit=commit,elapsed_s=elapsed,streams=st,usage=total,load_rows=counts,
        gpu_peak_MiB=max(int(r.split(',')[1].split()[0]) for r in (j/'gpu.csv').read_text().splitlines()[1:] if 'MiB' in r),
        physical=physical(p),scope='Single contingent successor after a verified developer prefix. No automatic release.')
    if write:
        dest=Path('rua_r08f')/tag
        dest.mkdir()
        out['archive']=export(p,[j/'gpu.csv',meta,j/'log'],dest,set(folder.glob('*'))|{p/f'r05-frame-{step}.npz'})
        (dest/'revision.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    return out


def compare(tags,write=False):
    rows={k:audit(k,write) for k in tags}
    for tag,x in rows.items():
        print(tag, x['step'],x['proposed'][1] if x['proposed'] else None,
              x['review'][1] if x['review'] else None,x['physical']['net_y_mm'],
              x['times']['input_count_after_send'],round(x['times']['first_token_minus_last_sample_ms'],1),
              round(x['times']['ready_minus_last_sample_ms'],1),x['usage']['total_tokens'],x['elapsed_s'])
    ctrl=get_root('F018')[1]
    for tag,row in rows.items():
        p=get_root(tag)[1]
        diffs={}
        for n in (60,65,70,75,80):
            with np.load(p/f'r05-frame-{n}.npz') as a,np.load(ctrl/f'r05-frame-{n}.npz') as b:
                diffs[n]={}
                for key in ('agentview','robot0_eye_in_hand'):
                    diff=np.any(a[key]!=b[key],axis=2)
                    xy=np.argwhere(diff)
                    diffs[n][key]=dict(pixels=int(diff.sum()),depth_equal=np.array_equal(a[key+'_z'],b[key+'_z']),
                          yx_min=xy.min(0).tolist() if diff.any() else None,yx_max=xy.max(0).tolist() if diff.any() else None)
        row['differences_to_F018']=diffs
    if write and tuple(tags)==BASELINE:
        out={t:{k:v for k,v in row.items() if k in ('step','prefix','first_wire','second_wire','second_without_images',
            'differences_to_F018','review','times','commit','usage')} for t,row in rows.items()}
        Path('rua_r08f/revision_controls.json').write_text(json.dumps(out,indent=1)+'\n')
    return rows


if __name__=='__main__':
    compare([x for x in sys.argv[1:] if x in CASES] or list(BASELINE),'--export' in sys.argv)
