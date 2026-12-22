import json,time,urllib.request,urllib.error,http.client
from pathlib import Path
root=Path(__file__).resolve().parent
url='http://127.0.0.1:19040'
def call(path,body=None):
    req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=8) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
def request(rid,text):
    return dict(profile='openarm-g-native',model='qwen4',client_request_id=rid,run_id='M03-S01-check',temperature=0,reasoning_effort='low',messages=[dict(role='user',content=text)],tools=[])
while not (root/'service/ready.json').exists():
    if (root/'exit').exists():raise RuntimeError('service failed')
    time.sleep(2)
print('ready',flush=True)
payload=request('short01','Reply with only the word READY.')
assert call('/submit',payload)[0]==202
while True:
    status,data=call('/requests/short01')
    if 'failure' in data:raise RuntimeError(data)
    if 'response' in data:break
    time.sleep(.5)
assert data['response'].get('choices'),data
(root/'short-evidence.json').write_text(json.dumps(data,indent=2))
print('normal',data['response']['usage'],flush=True)
assert call('/submit',payload)[0]==409
long=request('cancel01','Write the integers from 1 through 10000 in order, separated by spaces.')
c=http.client.HTTPConnection('127.0.0.1',19040,timeout=8)
c.request('POST','/submit',json.dumps(long),{'Content-Type':'application/json'});c.close()
while True:
    status,data=call('/requests/cancel01')
    if status==404:time.sleep(.2);continue
    assert status==200
    if 'response' in data:raise RuntimeError('long control completed before cancellation')
    if 'failure' in data:raise RuntimeError(data)
    if (data['progress'].get('generated_tokens') or 0)>=16:break
    time.sleep(.1)
(root/'partial-evidence.json').write_text(json.dumps(data,indent=2))
assert call('/cancel',dict(request_id='nonexistent'))[0]==404
assert call('/')[1]['alive'] is True
code,cancel=call('/cancel',dict(request_id='cancel01'))
assert code==200 and cancel['worker_reaped'] and not cancel['generation_complete']
assert call('/')[1]['alive'] is False
(root/'cancel-evidence.json').write_text(json.dumps(cancel,indent=2))
print('cancelled',cancel,flush=True)
