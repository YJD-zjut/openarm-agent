from pathlib import Path
import json
from rua_r07c.contact225 import audit

if __name__=='__main__':
    results={}
    for n,i in [(221,2),(222,1),(223,1),(224,1),(225,0)]:
        run=json.loads((Path(__file__).parent/f'results/R07S{n}/session_cost.json').read_bytes())['run']
        results[n]=audit(Path('runs')/run,i)
    print(json.dumps(results,indent=2))
