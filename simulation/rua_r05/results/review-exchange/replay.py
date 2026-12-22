"""Zero-generation local frontend check of every previously requested sample."""
import json,sys,subprocess
from pathlib import Path
from rua_r05.review_exchange import attach
from rua_r05.signal_history import check, verify
for p in ('D008-013-summary.json','D020-025/summary.json'):
    for z in json.loads((Path(__file__).parent.parent/p).read_bytes()):
        root,=[d/z['run'] for d in map(Path,sys.argv[1:]) if (d/z['run']).exists()]
        for i in range(1,len(z['history'])+1):
            packet=json.loads((root/f'candidate-{i}.json').read_bytes())
            verify(root,packet)
            if i>1:
                wire=json.loads((root/f'{i}.wire').read_bytes())
                revised=attach(root,wire,prior,i,packet['source'])
                prompt,_,_=json.loads(subprocess.check_output(['/usr/bin/python3','r01_v2_count.py'],
                                             input=json.dumps(revised).encode()))
                check(prompt.count('<|image_pad|>')==2 and '"recorded pick sample"' in prompt
                      and 'review_at' in prompt,'template')
                check(revised['messages'][-1]==wire['messages'][-1],'payload')
            prior=packet
        print(z['tag'],len(z['history'])-1,'native read turns verified')
