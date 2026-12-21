"""Panda archived observations only.  No physical replay or access to runtime."""
import sys,json,base64,io,os,hashlib
from pathlib import Path
from PIL import Image
from rua_r04a.panda_files import archive
root=Path(sys.argv[1])/'r03c_data'
out=Path(os.environ['R04_OUTPUT'])
def sha(b):return hashlib.sha256(b).hexdigest()
def load(path):return json.loads(path.read_bytes())
def audit(tag):
    p=root/f'R04S{tag}'
    files,count,wire,data=archive(p)
    def lines(f):
        raw=f.read_bytes()
        assert sha(raw)==files[f.name],f
        return list(map(json.loads,raw.splitlines()))
    events=lines(next(p.glob('?'*32+'.jsonl')))
    a=data('a11.jsonl')
    end=events[-1]
    assert end['kind']=='end'
    def sample(r):
        o=r['objects']['19']
        tabletop=[z[4]*1000 for z in r['pairs'] if {z[2],z[3]}=={1,19}]
        return dict(sim=r['time'],terminal=r['terminal'],links=o['links'],signed_gap_mm=o['clearance']*1000,
                    pairs_mm=tabletop,tip_contacts=r['fingers'],x=o['xyz'][0])
    info=dict(end=end,dispatch=sum(e['kind']=='dispatch' for e in events),
              last_receipt=[r for r in events if r['kind']=='receipt'][-1]['result'],
              last_pair=[sample(r) for r in a[-2:]])
    if tag<=214:
        print(tag,info['dispatch'],end['unknown'],[(round(r['signed_gap_mm'],6),r['links']) for r in info['last_pair']])
    else:
        clock=lines(p/'clock.jsonl')
        def items(k):return [e for e in clock if e['kind']==k]
        begin,=items('transfer_begin')
        finish,=items('transfer_end')
        x={round(r['time']*20):r['objects']['19']['xyz'][0] for r in a if r['terminal']}
        def shift(step):return round(1000*(x[step]-x[begin['step']]),3)
        info['drift_from_step81_mm']=round(1000*(x[begin['step']]-x[81]),3)
        info['signal_rgb_at_146_219']=[]
        info.update(start=begin,finish=finish,watch=items('watch_sample'),revoke=items('revoke'),
                    dx_first_mm=shift(finish['step']),dx_final_mm=shift(max(x)),turns=[])
        xy=None
        for i in range(1,count+1):
            w=wire(i)
            r=load(p/f'{i}.response')
            c=load(p/f'candidate-{i}.json')
            assert c['wire']==files[f'{i}.wire'] and c['response_sha']==files[f'{i}.response']
            assert c['spent']==r['usage']['total_tokens']
            msg=r['choices'][0]['message']
            action=msg.get('tool_calls') or []
            if action:
                f=action[0]['function']
                args=json.loads(f['arguments'])
                assert c['call']==[action[0]['id'],f['name'],args]
                if 'watch_xy' in args:xy=tuple(args['watch_xy'])
            else:assert not c.get('call')
            raw=[base64.b64decode(z['image_url']['url'].split(',')[1]) for m in w['messages']
                 if isinstance(m['content'],list) for z in m['content'] if z['type']=='image_url']
            rgb=None
            if raw:
                with Image.open(io.BytesIO(raw[0])) as pic:info['signal_rgb_at_146_219'].append(pic.getpixel((146,219)))
            if xy and raw:
                with Image.open(io.BytesIO(raw[0])) as pic:rgb=pic.getpixel(xy)
            info['turns'].append(dict(epoch=i,source=c['source']['step'],image_sha=list(map(sha,raw)),
                    send_vs_end_ms=round((c['send_ns']-finish['ns'])/1e6,3),
                    ready_vs_end_ms=round((c['ready_ns']-finish['ns'])/1e6,3),
                    xy=xy,rgb=rgb,call=c.get('call'),tokens=c['spent']))
        print(tag,[x['step'] for x in info['revoke']],info['dx_first_mm'],info['dx_final_mm'],
              [(t['source'],t['send_vs_end_ms'],t['rgb']) for t in info['turns'][:4]])
    (out/f'{tag}.json').write_text(json.dumps(info,indent=2))
for tag in map(int,sys.argv[2:]):audit(tag)
