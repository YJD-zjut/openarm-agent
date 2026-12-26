"""Receipt-paired evidence available at action and at final answer, not asserted use."""
from hashlib import sha256
import json
import re
import sys

import numpy as np

from rua_r06m.cue_audit import check, images, out
from rua_r06m.exchange_review import audit


def inspect(n, *, unknown=False):
    pack = 'I01-R06PACK'+str(n)
    tag = 'R06S%03d'%n
    root, mask, side, snap, change = check(tag,pack,unknown=unknown)
    lineage = audit(n,pack)
    assert lineage['run'] == root.name
    cache = {}

    def pixels(image):
        xy = image[mask].astype(int)
        counts = {}
        for i in (0, 2):
            contrast = xy[:,i] - np.delete(xy,i,axis=1).max(axis=1)
            counts['red' if i==0 else 'blue'] = [int((contrast>cut).sum()) for cut in (20,40,60)]
        return dict(sha256=sha256(image.astype('uint8').tobytes()).hexdigest(),**counts)

    def full_frames(wire):
        for m in wire['messages']:
            content=m['content']
            if not isinstance(content,list):continue
            for label,frame in zip(content,content[1:]):
                if label.get('text')!='agentview' or frame['type']!='image_url':continue
                k=sha256(frame['image_url']['url'].encode()).hexdigest()
                if k not in cache:
                    x,=images({'messages':[dict(content=[frame])]})
                    cache[k]=pixels(x)
                yield cache[k]

    rows=[]
    for t in range(1,1+len(list(root.glob('*.wire')))):
        wire=json.loads((root/f'{t}.wire').read_bytes())
        msg=json.loads((root/f'{t}.response').read_bytes())['choices'][0]['message']
        frames=list(full_frames(wire))
        # Exclude task mapping (blue -> -Y, red -> +Y). This counts literal
        # mentions, not information entailed by a direction or a reference.
        text=[m['content'] for m in wire['messages'] if type(m['content'])==str
              and m['role']!='system' and not m['content'].startswith('Active goal')]
        words=re.findall(r'\b(?:blue|red)\b',' '.join(text),re.I)
        calls=[(c['id'],c['function']['name']) for c in msg.get('tool_calls') or []]
        row=dict(turn=t, scene=[x['sha256'] for x in frames],
                 non_task_mentions=[x.lower() for x in words],
                 text_evidence=any('historical_opinion' in s for s in text),
                 recall_offered=sorted({x['function']['name'] for x in wire['tools']}
                                       & {'recall','past_view','sensor_history'}),
                 calls=calls)
        if msg.get('content'):
            row['output_relevant']=[s.strip() for s in msg['content'].splitlines()
                                    if re.search(r'\b(?:signal|blue|red|colou?r)\b',s,re.I)]
        for c in msg.get('tool_calls') or []:
            if c['function']['name']=='move':
                row['move']=json.loads(c['function']['arguments'])
        rows.append(row)
    result=dict(episode=lineage,area=int(mask.sum()),side=pixels(side),capture_step=snap['step'],
                change_step=change['step'], frame_stamp_minus_renderer_ns=snap['capture_ns']-change['ns'],
                images=list(cache.values()),rows=rows)
    (out/(tag+'-history.json')).write_text(json.dumps(result,indent=2,ensure_ascii=False))
    def first(key):
        by_hash={x['sha256']:x for x in cache.values()}
        return next((r['turn'] for r in rows if any(by_hash[h][key][1]>mask.sum()/2 for h in r['scene'])),None)
    print('blue/red first majority',first('blue'),first('red'),'side',result['side'],'last',rows[-1])


if __name__=='__main__':
    inspect(int(sys.argv[1]))
