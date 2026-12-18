"""Verify delivery, original sensor bytes and independent physical status separately."""
import json,hashlib,sys,gzip,base64,io
from PIL import Image
from r03f_evidence import root,events

def check(tag):
    e=events(tag)
    d=root/tag
    def one(k):v,=[x for x in e if x['kind']==k];return v
    assert (d/'evaluation/trace.jsonl').read_bytes().startswith((root/'ES10/evaluation/trace.jsonl').read_bytes())
    if any(x['kind']=='no_report_opportunity' for x in e):return dict(tag=tag,no_pair=True,outcome=one('loaded_outcome'))
    s=one('report_snapshot')
    pair=one('report_received')
    rec={x['id']:x for x in e}
    sample=rec[s['sample']]
    receipt=rec[s['receipt']]
    msgs=json.loads((d/'2.wire.refs').read_bytes())['messages']
    assert msgs[-3]['tool_call_id']==receipt['call_id']==msgs[-4]['tool_calls'][0]['id']
    assert json.loads(msgs[-3]['content'])==receipt['result']
    img=msgs[-2]['content']
    info=json.loads(img[0]['text'])
    assert info['snapshot']['snapshot_id']==sample['snapshot_id']==receipt['result']['snapshot_id']
    assert info['body']==sample['state']
    for i,cam in [(2,'agentview'),(4,'robot0_eye_in_hand')]:
        assert img[i-1]['text']==cam
        key=img[i]['image_url']['url'].split('@R02PNG')[1][:-1]
        pic=Image.open(io.BytesIO(base64.b64decode((root/(key+'.b64')).read_bytes(),validate=True)))
        assert hashlib.sha256(pic.tobytes()).hexdigest()==sample['hashes'][cam]
    pp=[json.loads((d/f'candidate-{j}.json').read_bytes()) for j in [1,2]]
    for i,p in enumerate(pp,1):
        assert p['wire']==json.loads((d/'files.json').read_bytes())[f'{i}.wire']
        assert p['response_sha']==hashlib.sha256((d/f'{i}.response').read_bytes()).hexdigest()
    assert pp[1]['snapshot_ns']==sample['wall_ns']<=pp[1]['send_ns']<=pp[1]['response_ns']<=pair['wall_ns']
    assert pair['snapshot_step']==s['step']==sample['state']['steps']==one('loaded_outcome')['step']
    assert not any(x['kind']=='dispatch' and 'hold_steps' not in x['cmd'] for x in e[e.index(s):])
    ts=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    a,b=[next(row for row in reversed(ts) if row['terminal'] and abs(row['time']-.05*step)<1e-7)
         for step in [s['step'],pair['step']]]
    answer=json.loads((d/'2.response').read_bytes())['choices'][0]['message']['content']
    return dict(tag=tag,steps=[81,s['step'],pair['step']],tokens=sum(p['spent'] for p in pp),
                after_sample_ms=round((pair['wall_ns']-sample['wall_ns'])/1e6,2),
                net_mm=[round(x['objects']['19']['clearance']*1000,2) for x in [a,b]],
                late=pair['late'],unknown=e[-1]['unknown'],answer=answer)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:print(json.dumps(check(tag)))
