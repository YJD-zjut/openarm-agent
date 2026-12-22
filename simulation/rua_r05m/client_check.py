import json,os
from pathlib import Path
from rua_r05m.client import MonitoredService
from deploy.monitor.open_worker import PROFILE
m=MonitoredService(262144,port=19140,timeout=10,thinking=False,run_id='M03-C01')
w=dict(profile=PROFILE,model='qwen4',temperature=0,reasoning_effort='low',messages=[dict(role='user',content='Call report with value 7.')],tools=[dict(type='function',function=dict(name='report',description='Report integer in a synthetic interface test.',parameters=dict(type='object',properties=dict(value=dict(type='integer')),required=['value'],additionalProperties=False)))])
r=m(w)
assert r['delivery']=='reply_received' and not r.get('error'),r
assert r['client_request_id']==m.last_request_id and m.blocked is False
c,=r['choices'][0]['message']['tool_calls']
assert c['function']['name']=='report' and json.loads(c['function']['arguments'])=={'value':7}
p=Path(os.environ['R04_OUTPUT']);(p/'wire.json').write_text(json.dumps(w));(p/'response.json').write_text(json.dumps(r));(p/'progress.json').write_text(json.dumps(m.latest_progress))
print('existing native identity/profile/accounting validator accepted monitored tool reply',r['usage'])
