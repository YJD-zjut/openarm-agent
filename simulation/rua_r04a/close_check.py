"""One already returned D close. No simulation, inference or replay."""
import sys,json
from pathlib import Path
from backend import SCHEMA
from r04a_arguments import validate_call,NotStarted
from rua_r04a.close_contract import close_schema

p=Path(sys.argv[1])
read=lambda f:json.loads((p/(f+'.json')).read_bytes())
api=read('38.request')['tools']
msg=read('38.response')['choices'][0]['message']['tool_calls'][0]
c=json.loads(msg['function']['arguments'])
name=msg['function']['name']
assert 'snapshot_id' not in c and c['after_operation']==3
r=read('39.request')['messages'][-1]
assert r['tool_call_id']==msg['id']
result=json.loads(r['content'])
assert result['error']=='stale_snapshot' and result['dispatched'] is False
assert result['body_measurement']['operation_number']==3
validate_call(name,c,api,SCHEMA,3)
print('original',msg['id'],list(c),result['error'],result['dispatched'])
new=close_schema(api)
assert api==read('38.request')['tools']
def check(args,key=None):
    try:validate_call(name,args,new,SCHEMA,3)
    except NotStarted as exc:
        assert key and key in str(exc.feedback) and exc.feedback['dispatched'] is False
        print('before_handler',key)
    else:
        assert key is None
        print('schema_only',args.get('gripper_command',args['action']))
check(c,'snapshot_id')
positive=dict(c,snapshot_id='synthetic')
check(positive)
check(dict(positive,snapshot_id=''),'snapshot_id')
check({k:v for k,v in positive.items() if k!='contact_ref'},'contact_ref')
check(dict(positive,after_operation=2),'operation_identity')
base=dict(assessment=dict(holding_state='empty',reason='protocol check'),after_operation=3)
check(dict(base,action='gripper',gripper_command='open'))
check(dict(base,action='move_relative',translation_m=[0,0,.001],rotation_vector_rad=[0,0,0],frame='base'))
