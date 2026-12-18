"""Independent source-manifest validation, including lossless wire restoration."""
import json,gzip,hashlib,re,sys
from pathlib import Path
root=Path(sys.argv[1]);out={}
cases=['r02_evidence/E/base3302','r02_evidence/E/E14102','r02_evidence/E/D2','r03_data/plan3302','r03_data/plan4102','r03_data/memory4102','r03b_data/raw4102','r03b_data/kept4102','r03b_data/conditional4102','r03c_data/C12b-D2','r03c_data/C14-P','r03c_data/C18']
for case in cases:
 p=root/case;manifest=json.loads((p/'files.json').read_text());verified=[];missing=[];wiretools=[]
 for name,h in manifest.items():
  f=p/name;data=None
  if f.exists():data=f.read_bytes()
  elif name.endswith('.wire') and (p/(name+'.refs')).exists():
   data=re.sub(b'@R02PNG([0-9a-f]{64})@',lambda m:(p.parent/(m[1].decode()+'.b64')).read_bytes(),(p/(name+'.refs')).read_bytes())
  elif (p/(Path(name).name+'.gz')).exists():data=gzip.decompress((p/(Path(name).name+'.gz')).read_bytes())
  if data is None:missing.append(name);continue
  assert hashlib.sha256(data).hexdigest()==h,(case,name)
  verified.append(name)
  if name.endswith('.wire'):
   w=json.loads(data);wiretools.append(dict(wire=name,model=w.get('model'),tool_messages=sum(m.get('role')=='tool' for m in w['messages'])))
 out[case]=dict(verified_count=len(verified),missing_originals=missing,wires=wiretools,scope='source identity check, not physical score or full remote backup certification')
print(json.dumps(out,indent=2))
