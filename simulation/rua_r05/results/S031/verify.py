"""Post-run only. Bind delivered release descriptions to native action choices."""
import sys,json
from pathlib import Path
from rua_r05.results.S030.release import inspect
from rua_r05.ordered_placements import evaluate
p=Path(sys.argv[1])
r=evaluate(p)
assert not r['end']['unknown'] and not r['end']['locked']
opens=[]
answers=[]
for n in range(1,55):
    t=json.loads((p/f'{n}.wire').read_bytes())['tools']
    g,=[x['function'] for x in t if x['function']['name']=='gripper']
    assert 'temporary loss of opposed contact' in g['description']
    m=json.loads((p/f'{n}.response').read_bytes())['choices'][0]['message']
    if not m.get('tool_calls'):answers.append(n)
    for c in m.get('tool_calls',[]):
        f=c['function']
        if f['name']=='gripper':
            a=json.loads(f['arguments'])
            if a.pop('command')=='open':opens.append((n,dict(grip=-1,**a)))
assert answers==[25,54]
releases=inspect(p)
assert [a for n,a in opens]==[a['command'] for a in releases]
assert [x['target'] for x in releases]==['19','21']
print(json.dumps(dict(release_description_delivered=54,answers=answers,opens=opens,physical=releases),indent=2))
