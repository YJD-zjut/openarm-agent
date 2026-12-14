"""Build a review queue, not training labels from generated claims."""
from pathlib import Path
import sys,json,hashlib
def read(p):return json.loads(p.read_text())
for line in Path(sys.argv[1]).read_text().splitlines():
    a=json.loads(line);p=Path('runs')/a['run']
    fixed=a['group'] not in ('A18c','B18c')
    events=read(Path('runs')/a['group']/a['key']/'run.json') if fixed else read(p/'events.json')
    rows=events['calls']
    phase=''
    for m in a['motion']:
        c=rows[m['call']];r=c['result']
        assert r['after']['steps']==m['step']
        phase='lift' if c['tool']=='execute_grasp_attempt' else 'place'
        outcome='interrupted' if m['status']!='motion_completed' else (
            ('target_up' if m['raised']==['butter_1'] else 'other_up' if 'butter_1' not in m['raised'] and m['raised'] else 'review')
            if phase=='lift' else 'review_relation')
        print(json.dumps(dict(family='D7_cycle',layout=a['key'],group=a['group'],run=p.name,
            source='fixed' if fixed else ('replay' if c['i']<a.get('forced',0) else 'model'),
            phase=phase,request=c.get('i'),call=m['call'],step_interval=[r['before']['steps']+1,m['step']],
            supervision='offline_state_delta_and_receipt',finding=outcome,raised=m['raised'],
            final_predicate=a['official'],training_allowed=False)))
    if fixed:continue
    for j in range(a.get('forced',0),len(events['requests'])):
        prior=[m for m in a['motion'] if m['request']<j]
        stage='before_motion' if not prior else 'after_'+prior[-1]['name']
        req=p/f'{j}.request.json';ans=p/f'{j}.response.json'
        resp=read(ans);answer=resp['choices'][0]['message'] if 'choices' in resp else {}
        tools=[c['tool'] for c in rows if c['i']==j]
        print(json.dumps(dict(family='D7_cycle',layout=a['key'],group=a['group'],run=p.name,
            source='api_error' if 'error' in resp else 'model',phase=stage,request=j,input=str(req),output=str(ans),
            tools=tools,claim_needs_review=bool(answer.get('content')),
            previous_motion_call=prior[-1]['call'] if prior else None,
            training_allowed=False,supervision='none_until_review')))
