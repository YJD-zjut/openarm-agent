import sys,json
from pathlib import Path
def data(p):return [json.loads(l[5:]) for l in Path(p).read_text().splitlines() if l.startswith('MROW')]
if __name__=='__main__':
 for a in data(sys.argv[1]):
  z=a['track'][-1];print(a['mode'],a['key'],a['steps'],a['official'],a['actions'][0].get('eligible_lift'),a['actions'][-1].get('placed'),z['basket_contacts'],z['gripped'])
