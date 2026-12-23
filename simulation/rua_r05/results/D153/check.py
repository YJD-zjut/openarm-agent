"""Audit completed S029 exchanges 64–66; no new inference or physical step."""
import json,base64,hashlib,io
from pathlib import Path
import numpy as np
from PIL import Image
r=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
response=json.loads((r/'64.response').read_bytes())
assert [c['function']['name']for c in response['choices'][0]['message']['tool_calls']]==['sensor_history','last_receipt']
wire65=json.loads((r/'65.wire').read_bytes())
ids=[c['id']for c in response['choices'][0]['message']['tool_calls']]
receipts={m['tool_call_id']:json.loads(m['content'])for m in wire65['messages']if m['role']=='tool'}
assert all(receipts[i]['status']=='read'for i in ids)
assert 510 in receipts[ids[0]]['steps']
assert receipts[ids[1]]['historical'] is True
wire66=json.loads((r/'66.wire').read_bytes())
response66=json.loads((r/'66.response').read_bytes());assert response66['choices'] and response66['model']=='qwen4'
req65=json.loads((r/'65.response').read_bytes())['choices'][0]['message']['tool_calls'][0]
receipt=json.loads(next(m['content']for m in wire66['messages']if m.get('tool_call_id')==req65['id']))
assert receipt['status']=='read'and receipt['action_snapshot']is False
assert receipt['source']['step']==510
pack=r/'r05-frame-510.npz';assert receipt['source']['evidence']=='sha256:'+hashlib.sha256(pack.read_bytes()).hexdigest()
image=next(m for m in reversed(wire66['messages'])if isinstance(m.get('content'),list)and m['content'][0].get('text','').startswith('Historical only. Sensor capture; no action snapshot.'))
parts=[x for x in image['content']if x['type']=='image_url'];assert len(parts)==2
checks=[]
with np.load(pack,allow_pickle=False)as z:
 for camera,item in zip(('agentview','robot0_eye_in_hand'),parts):
  arr=np.asarray(Image.open(io.BytesIO(base64.b64decode(item['image_url']['url'].split(',')[1]))));assert np.array_equal(arr,z[camera]);checks.append(dict(camera=camera,pixel_sha256=hashlib.sha256(arr.tobytes()).hexdigest()))
events=list(map(json.loads,next(r.glob('?'*32+'.jsonl')).read_text().splitlines()))
iso=next(e for e in events if e['kind']=='isolated');following=[e for e in events[events.index(iso)+1:]if e['kind']=='dispatch'];assert not following
hashes={name:hashlib.sha256((r/name).read_bytes()).hexdigest()for name in ('64.response','65.wire','65.response','66.wire','66.response','r05-frame-510.npz')}
print(json.dumps(dict(run=r.name,native_batch=['sensor_history','last_receipt'],both_receipts_read=True,
 historical_pixels=checks,frame_step=510,frame_sim_s=receipt['source']['sim_s'],actual_next_model_response_exists=True,
 no_dispatch_after_isolation_at_audit=True,hashes=hashes,
 model_generations=0,physical_steps=0,scope='Existing completed exchanges and pixel delivery only; no inferred attention, correctness, action permission, recovery or final episode outcome.'),indent=2))
