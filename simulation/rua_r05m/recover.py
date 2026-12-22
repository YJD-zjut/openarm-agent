import json,time,urllib.request,urllib.error
from pathlib import Path
root=Path(__file__).resolve().parent
url='http://127.0.0.1:19040'
def call(path,body=None):
 req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=8) as r:return r.status,json.load(r)
 except urllib.error.HTTPError as e:return e.code,json.load(e)
code,data=call('/requests/cancel01');assert code==200
(root/'partial-recovered.json').write_text(json.dumps(data,indent=2))
assert 'response' not in data and 'failure' not in data
assert (data['progress'].get('generated_tokens') or 0)>0
assert call('/cancel',dict(request_id='nonexistent'))[0]==404
assert call('/')[1]['alive']
code,value=call('/cancel',dict(request_id='cancel01'));assert code==200 and value['worker_reaped']
assert call('/')[1]['alive'] is False
(root/'cancel-evidence.json').write_text(json.dumps(value,indent=2))
print('cancel verified',value,flush=True)
