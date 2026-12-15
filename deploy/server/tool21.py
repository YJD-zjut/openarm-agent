"""Non-actuating double-view native tool syntax probe."""
import base64,json,sys
from pathlib import Path
from native21 import parse
D=Path(__file__).resolve().parent
if sys.argv[1]=='make':
    images=[dict(type='image_url',image_url={'url':'data:image/png;base64,'+base64.b64encode((D/'desktop'/('1810_10_'+cam+'.png')).read_bytes()).decode()}) for cam in ('agentview','robot0_eye_in_hand')]
    images.append(dict(type='text',text='These are two camera observations. Call get_robot_state once to read the current gripper state.'))
    print(json.dumps(dict(messages=[dict(role='user',content=images)],tools=[dict(type='function',function=dict(name='get_robot_state',description='Read end effector and gripper state',parameters=dict(type='object',properties={},required=[])))])))
else:
    ready,r=map(json.loads,Path(sys.argv[2]).read_text().splitlines())
    assert ready['ready'] and r['images']==2
    c,=r['choices'][0]['message']['tool_calls']
    assert c['function']['name']=='get_robot_state' and json.loads(c['function']['arguments'])=={}
    print('NATIVE TOOL PASS',r['usage'],r['seconds'],r['peak_bytes'])
