from pathlib import Path
import re,json
from collections import Counter,defaultdict
names={15:'chocolate pudding',28:'tomato sauce',41:'butter'}
for g in ['vision18b','held18b','repeat18b']:
    p=Path('runs')/g
    scores=defaultdict(Counter);joint=defaultdict(list)
    for x in map(json.loads,(p/'index.jsonl').read_text().splitlines()):
        m=x['m'];s=scores[m];out=json.loads((p/f"{x['k']}.response.json").read_text())
        ch=out['choices'][0];a=ch['message']['content'].strip().lower()
        target=x['q']==names[x['j']]
        label='yes' if target else 'no'
        s['correct']+=int(a==label)
        s['truncated']+=int(ch['finish_reason']=='length')
        s['tokens']+=out['usage']['total_tokens'];s['seconds']+=x['sec']
        s['invalid']+=int(a not in ('yes','no','unknown'))
        s['first_word']+=int(bool(re.match(r'^\**'+label+r'\b',a)))
        s['true_yes' if target else 'false_yes']+=int(a=='yes')
        s['unknown']+=int(a=='unknown')
        s['N']+=1
        joint[(m,x['i'],x['q'] if g=='vision18b' else 'held')].append(a==label)
    for key,t in joint.items():
        assert len(t)==3
        scores[key[0]]['trios']+=int(all(t))
    print(json.dumps(scores))
