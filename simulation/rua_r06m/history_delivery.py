"""Verify actual historical image delivery and contrast with body at read time. Offline only."""
from pathlib import Path
from hashlib import sha256
import json,os,io,base64,sys,tarfile
from copy import deepcopy
from PIL import Image
import numpy as np
from .goal_windows import trace

out=Path(os.environ['R04_OUTPUT'])
portable=len(sys.argv)==2
base=Path(sys.argv[1]) if portable else out.parent
job=base/'M05-R06HIST1'
run=(job/'run').read_text()
assert len(run)==32 and run.isalnum()
root=(out if portable else Path('runs'))/run
if portable:
    package=base/'review.tar.xz'
    assert sha256(package.read_bytes()).hexdigest()==(base/'review.sha256').read_text().split()[0]
    original={k:v for v,k in (line.split(None,1) for line in (base/'I01-R06HISTCHECK/manifest.sha256').read_text().splitlines())}
    root.mkdir()
    with tarfile.open(package,'r|xz') as archive:
        for entry in archive:
            name=Path(entry.name)
            assert entry.isfile() and not name.is_absolute() and '..' not in name.parts
            raw=archive.extractfile(entry).read()
            assert sha256(raw).hexdigest()==original[entry.name]
            target=root/name
            target.parent.mkdir(exist_ok=True,parents=True)
            with target.open('xb') as f:f.write(raw)
def get(name):return json.loads((root/name).read_bytes())
events=get('events.json')
assert trace(root)==json.loads((job/'trace.json').read_bytes())
assert events['termination']=='stop' and len(get('operations.json'))==1
calls={e['i']:e['result'] for e in events['calls']}
assert len(calls)==len(events['calls']) and all(e['schema'] for e in events['calls'])
stream=list(map(json.loads,(root/'stream.jsonl').read_bytes().splitlines()))
assert len(stream)==calls[6]['cursor']==calls[11]['cursor'] and not calls[11]['events']
assert len(stream)==len(calls[6]['events'])
keep={1,2,len(stream)-1,len(stream)}|{e['revision'] for e in calls[7]['frames']}

images={}
for n,(e,logged) in enumerate(zip(stream,calls[6]['events']),1):
    assert e['run']==root.name and e['reference']==calls[0]['reference']
    assert e['revision']==n and e['captured_ns']<=e['received_ns']<=e['published_ns']<calls[7]['read_ns']
    assert all(e[key]==logged[key] for key in ('state_id','time_s','camera','evidence','revision'))
    if portable and n not in keep:continue
    raw=(root/'stream'/e['file']).read_bytes()
    assert 'sha256:'+sha256(raw).hexdigest()==e['evidence']
    with np.load(io.BytesIO(raw),allow_pickle=False) as packet:
        b=json.loads(str(packet['body']))
        assert b['state_id']==e['state_id'] and b['time_s']==e['time_s']
        if n in keep:images[n]=packet['rgb']

def readback(turn,history):
    tool,=[m for m in history if m.get('tool_call_id')=='fix-'+str(turn)]
    assert json.loads(tool['content'])==calls[turn]
    assert history[-2]==tool and history[-1]['role']=='user'
    parts=history[-1]['content']
    records=calls[turn]['frames']
    assert len(parts)==2*len(records)
    result={}
    for j,frame in enumerate(records):
        rev=frame['revision']
        event=stream[rev-1]
        text,pic=parts[j*2:j*2+2]
        assert frame['state_id']==event['state_id'] and frame['camera']==event['camera']
        assert text['text'].startswith(f"Recorded {event['camera']} / revision {rev} / ")
        image=base64.b64decode(pic['image_url']['url'].split(',',1)[1],validate=True)
        pixel=np.asarray(Image.open(io.BytesIO(image)))
        assert np.array_equal(pixel,images[rev])
        if turn==8:assert sha256(image).hexdigest()==frame['image_sha256']
        result[rev]=sha256(pixel.tobytes()).hexdigest()
    return result

h=get('8.request.json')['messages']
delivered=readback(7,h)
assert delivered==readback(8,get('9.request.json')['messages'])
assert len(delivered)==2
for swap in ((0,2),(1,3)):
    bad=deepcopy(h)
    p=bad[-1]['content']
    a,b=swap
    p[a],p[b]=p[b],p[a]
    try:readback(7,bad)
    except AssertionError:pass
    else:raise AssertionError('wrong camera payload accepted')
for i in (6,9,10,11):
    r,=[m for m in get(f'{i+1}.request.json')['messages'] if m.get('tool_call_id')=='fix-'+str(i)]
    assert json.loads(r['content'])==calls[i]
p=calls[10]
assert not p['dispatched'] and p['action_authorization'] is None and p['recency']['historical']
c=p['coverage']
assert {c['source']['state_id'],c['destination']['state_id']}=={stream[i-1]['state_id'] for i in delivered}
assert len({stream[i-1]['state_id'] for i in delivered})==1
assert calls[9]['query_id']==c['region_id'].split(':')[0]
t=c['source']['time_s']
assert t==c['destination']['time_s']<events['sim_s']
# Evaluation-only channel opened after packet verification.
w=get('window.json')
stop=w['T1']
assert stop==w['T0'][-1] and stop['t']==events['sim_s']
a=get('layout.json')['block0']
with np.load(root/'physics.npz') as z:
    start,=np.flatnonzero(z['time']==stream[0]['time_s'])
    mid,=np.flatnonzero(z['time']==t)
    initial=z['qpos'][start,a:a+3]
    selected=z['qpos'][mid,a:a+3]
    q=z['qpos'][mid,:a]
    assert np.array_equal(q,np.array(json.loads(str(np.load(root/'stream'/stream[min(delivered)-1]['file'])['body']))['joints']))
end=np.array(stop['qpos'][a:a+3])
report=dict(portable=portable,run=root.name,total=len(stream),kept=sorted(keep),delivered_rgb_sha256=delivered,
            time_s=t,as_of_s=stop['t'],age_s=stop['t']-t,selected_contacts=get('contacts.json')[mid],
            final_contacts=stop['contacts'],selected_minus_initial_mm=(1000*(selected-initial)).tolist(),
            end_minus_selected_mm=(1000*(end-selected)).tolist(),negative_controls=2,
            wall_capture_gap_ms=abs(stream[min(delivered)-1]['captured_ns']-stream[max(delivered)-1]['captured_ns'])/1e6,
            synthetic_requests=len(events['requests']),policy_calls=0)
if portable:
    expected=json.loads((base/'I01-R06HISTCHECK/result.json').read_bytes())
    assert json.loads(json.dumps(report))==dict(expected,portable=True)
(out/'result.json').write_text(json.dumps(report,indent=2))
(out/'manifest.sha256').write_text(''.join(sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(root))+'\n'
    for f in sorted(root.rglob('*')) if f.is_file()))
print(report)
