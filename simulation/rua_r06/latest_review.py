"""Post-run handoff times, exact historical images actually seen, and call identity."""
import json
import sys
from hashlib import sha256
from pathlib import Path
from r04_event import tap
from rua_r06.watch import caption,render
from rua_r06.reconcile import check,lines


def review(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    clock=lines(root/'clock.jsonl') if (root/'clock.jsonl').exists() else []
    frames={}
    rows=[]
    for e in events:
        if e['kind']=='latest_window':
            row=dict(call=e['call_id'],execution=e['execution'],seen=e['seen'],
                     prepared=len(e['stages']),projected=e['projected'],first_wire=None)
            rows.append(row)
            if not e['projected']:continue
            k=e['execution']
            receipt,=[x for x in events if x['kind']=='receipt' and x['call_id']==e['call_id']]
            check(receipt['result']['execution']==k and receipt['result']['status']=='motion_completed','receipt')
            i,=[i for i,x in enumerate(clock) if x['kind']=='pacing_boundary' and x['execution']==k]
            j=next((m for m in range(i+1,len(clock)) if clock[m]['kind']=='pacing_boundary'),len(clock))
            span=clock[i:j]
            pubs=[x for x in span if x['kind']=='publish']
            check([x['step'] for x in pubs]==e['seen'],'capture set')
            if e.get('first_projected'):
                f=e['stages'][0]
                check(len(pubs)>1 and e['start']<f['step']==pubs[0]['step']<pubs[-1]['step'],'first')
                src=tap(root/f"r05-frame-{f['step']}.npz",root.name,received_ns=f['received_ns'])
                check(src['step']==f['step'] and src['capture_ns']==f['capture_ns']
                      and src['evidence']==f['evidence'] and src['sim_s']==pubs[0]['sim'],'first identity')
                check(e['started_ns']<=f['capture_ns']<=pubs[0]['ns']<=e['returned_ns']
                      and f['received_ns']<=f['ready_ns']<=e['wall_ns'],'first clock')
                msg=render(root,src)
                msg['content'][0]['text']=caption(src)+msg['content'][0]['text']
                row['first_exposure']=dict(step=f['step'],first_wire=None,
                    ready_vs_return_ms=(f['ready_ns']-e['returned_ns'])/1e6)
                frames[caption(src)]=(msg,row['first_exposure'],e['wall_ns'])
            s=e['stages'][-1]
            check(s['step']==pubs[-1]['step'] and e['start']<s['step']<=e['end'],'latest')
            src=tap(root/f"r05-frame-{s['step']}.npz",root.name,received_ns=s['received_ns'])
            check(src['sim_s']==pubs[-1]['sim'] and src['step']==s['step']
                  and src['evidence']==s['evidence'] and src['capture_ns']==s['capture_ns'],'frame')
            check(e['started_ns']<=s['capture_ns']<=pubs[-1]['ns']<=e['returned_ns']<=e['wall_ns']
                  and s['received_ns']<=s['ready_ns']<=e['wall_ns'],'clock')
            last=max(x['ns'] for x in span if x['kind']=='input')
            row.update(step=s['step'],before_last_input=sum(x['ready_ns']<last for x in e['stages']),
                       ready_vs_last_input_ms=(s['ready_ns']-last)/1e6,
                       ready_vs_return_ms=(s['ready_ns']-e['returned_ns'])/1e6,
                       capture_to_return_ms=(e['returned_ns']-s['capture_ns'])/1e6)
            msg=render(root,src)
            msg['content'][0]['text']=caption(src)+msg['content'][0]['text']
            for side in events:
                if side["kind"]=="auto_opinion" and side["call_id"]==e["call_id"] and side["offered"]:
                    ref="motion-"+sha256(e["call_id"].encode()).hexdigest()
                    check(ref==side["reference"] and side["task"]==e["task"],"side binding")
                    msg["content"].append(dict(type="text",text="Optional read_review reference for a historical image review of this command, possibly pending. Not permission. "+ref))
            frames[caption(src)]=(msg,row,e['wall_ns'])
        elif e['kind']=='preflight':
            raw=(root/f"{e['turn']}.wire").read_bytes()
            check(sha256(raw).hexdigest()==e['wire'],'wire hash')
            for msg in json.loads(raw)['messages']:
                if msg['role']!='user' or not isinstance(msg['content'],list) or not msg['content']:continue
                text=msg['content'][0].get('text','')
                if not text.startswith('Historical dual image during this command'):continue
                key,=[k for k in frames if text.startswith(k)]
                image,row,t=frames[key]
                check(msg==image and t<=e['wall_ns'],'wire image')
                if row['first_wire'] is None:row['first_wire']=e['turn']
    return dict(rows=rows,unavailable=[e for e in events if e['kind']=='latest_unavailable'],
                change=[x for x in clock if x['kind']=='renderer_change_after_sample'],
                unknown=events[-1].get('unknown'),use=None)


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1])),indent=2,allow_nan=False))
