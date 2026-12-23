"""Materialize byte-identical, missing sparse fixtures only. Run from simulation."""
import hashlib, json, subprocess, sys
from pathlib import Path
from r02_family import PINS

files=['r03c_data/G2S41/control/audit.jsonl','r03c_data/G2S40/control/audit.jsonl','r03c_data/D15/a11.jsonl.gz']
files += [f'r03c_data/{case}/{i}.response' for case,idx in [('C11-3302',[7,12]),('C14-P',[3,7,14])] for i in idx]
files += [f'r03b_data/{case}4102/{i}.response' for case,i in [('raw',7),('kept',16),('conditional',17)]]
objects={name:subprocess.check_output(['git','show','b2a069ba:simulation/'+name]) for name in files}
for name,digest in PINS.items():
    data=(Path(sys.argv[1])/name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError(name)
    objects['runs/cross14/3502/'+name]=data
for name,data in objects.items():
    dest=Path(name)
    if dest.exists():
        if dest.read_bytes()!=data:
            raise ValueError(name)
    else:
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as f:
            f.write(data)
print(json.dumps({k:hashlib.sha256(v).hexdigest() for k,v in objects.items()},indent=2))
