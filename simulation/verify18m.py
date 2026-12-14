"""Post-hoc binary identity tests. Same views, change requested referent only."""
from fork18m import *
import base64,random
def messages(p,target):
 calls=read(p/'events.json')['calls']
 g=next(c for c in calls if c['tool']=='execute_grasp_attempt' and c['result'].get('fresh_snapshot'))
 ids=[calls[0]['result']['snapshot_id'],g['result']['fresh_snapshot']['snapshot_id']]
 def frame(f):return dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode()))
 frames=[frame(p/(key+camera+'.png')) for key in ids for camera in ['agentview','robot0_eye_in_hand']]
 prompt='Before and after the grasp attempt, each global then wrist. Is the object currently lifted by the gripper the '+target+'? Return exactly match, mismatch or uncertain. A successful motion alone does not establish identity.'
 return [dict(role='user',content=frames+[dict(type='text',text=prompt)])]
if __name__=='__main__':
 pairs=[('MC','P5')] if 'extra' in sys.argv else [('MA','J6'),('MA','P5'),('MB','P5')]
 jobs=[(mode,k,t) for mode,k in pairs for t in ['orange juice','chocolate pudding','bbq sauce']]
 random.Random(184).shuffle(jobs)
 folder=M/'verify';folder.mkdir(exist_ok='extra' in sys.argv)
 for mode,k,target in jobs:
  p=R/read(R/(mode+'18f')/k/'run.json')['run']
  assert not (folder/(mode+k+'-'+target.replace(' ','_')+'.request.json')).exists()
  d=dict(model='qwen4',messages=messages(p,target),temperature=0,reasoning_effort='low',max_tokens=1024)
  f=folder/(mode+k+'-'+target.replace(' ','_'))
  f.with_suffix('.request.json').write_text(json.dumps(d))
  t=time.monotonic();r=local(d)
  f.with_suffix('.response.json').write_text(json.dumps(dict(response=r,s=time.monotonic()-t)))
  print(f.name,str(r['choices'][0]['message']['content'])[:40],flush=True)
