"""Independent motion, timing and delivered-image audit. No simulator or inference."""
from pathlib import Path
import json,sys,io,base64,hashlib
import numpy as np
from PIL import Image
from rua_r04a.panda_files import archive

def xyz(r):return np.array(r['objects']['19']['xyz'])
def state(r):
    sides={g<16 for g,b,valid in r['fingers'] if valid and b==19 and 14<=g<=17}
    return len(sides),set(r['objects']['19']['links'])
for tag in (235,236,261,262,263,264):
    p=Path(sys.argv[1])/'r03c_data'/f'R04S{tag}'
    files,n,wire,data=archive(p)
    def raw(name):
        b=(p/name).read_bytes()
        assert hashlib.sha256(b).hexdigest()==files[name]
        return b
    audit=list(map(json.loads,raw('control/audit.jsonl').splitlines()))
    a=data('a11.jsonl')
    boundary=[r for r in a if r['terminal']]
    assert len(boundary)==len(audit)
    for r,b in zip(boundary,audit):
        assert abs(r['time']*20-b['end'])<1e-6 and b['scans']==25*(b['end']-b['start'])
    by_step={b['end']:r for b,r in zip(audit,boundary)}
    zero=[b['start'] for b in audit if b['end']==b['start']]
    print(tag,'zero',zero,'last',max(by_step),'requests',n)
    if tag<260:
        start=xyz(boundary[0])
        for i,r in by_step.items():
            print(i, state(r),np.round((xyz(r)-start)*1000,3))
        high=[r for r in a if state(r)==(2,set()) and xyz(r)[2]-start[2]>.03]
        print('from first >30',round((xyz(a[-1])-xyz(high[0]))[1]*1000,4),'peak',max(xyz(r)[2]-start[2] for r in high)*1000)
        last=[]
        for r in reversed(a):
            if tag==235:
                if state(r)!=(2,set()) or xyz(r)[2]-start[2]<=.03:break
            elif state(r)[1]!={1} or any(b==19 for g,b,*_ in r['fingers']):break
            last.append(r)
        print('tail seconds',last[0]['time']-last[-1]['time'],'max drift to end mm',1000*max(np.linalg.norm(xyz(r)-xyz(last[0])) for r in last),
              'tcp retract mm',1000*np.linalg.norm(np.subtract(last[0]['tcp'],last[-1]['tcp'])))
        continue
    clock=list(map(json.loads,raw('clock.jsonl').splitlines()))
    rows=lambda k:[r for r in clock if r['kind']==k]
    begin,=rows('transfer_begin')
    end,=rows('transfer_end')
    origin=xyz(by_step[begin['step']])
    inputs=rows('input')
    print('transfer',begin['step'],end['step'],'changes',[r['step'] for r in rows('renderer_change_after_sample')],
          'mm first, final',[(xyz(by_step[i])-origin)[0]*1000 for i in (end['step'],max(by_step))],
          'revocations',len(rows('revoke')),'post-end segments',[(b['start'],b['end']) for b in audit[-2:]],
          'non-opposed samples since transfer',sum(state(r)!=(2,set()) for r in a if r['time']>=begin['sim']))
    for i in range(1,n+1):
        c=json.loads(raw(f'candidate-{i}.json'))
        w=wire(i);msg=w['messages']
        imgs=[x['image_url']['url'] for x in msg[-1]['content'] if x.get('type')=='image_url']
        assert len(imgs)==2
        image=np.asarray(Image.open(io.BytesIO(base64.b64decode(imgs[0].split(',')[1]))))
        rgb=np.median(image[218:221,145:148],axis=(0,1))
        calls=json.loads(raw(f'{i}.response'))['choices'][0]['message'].get('tool_calls') or []
        assert c['wire']==files[f'{i}.wire'] and c['response_sha']==files[f'{i}.response']
        print(i,c['source']['step'],rgb,'feedback', 'first_motion_status' in msg[0]['content'],
              'ready minus end ms',round((c['ready_ns']-end['ns'])/1e6,2),'inputs',sum(c['send_ns']<=x['ns']<=c['ready_ns'] for x in inputs),
              [x['function'] for x in calls])
