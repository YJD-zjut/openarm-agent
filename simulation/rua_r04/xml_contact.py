"""Reconstruct the published adapted XML and bind first contact to named bodies."""
import gzip
from hashlib import sha256
import importlib.util
import json
import os
import sys
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

base=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'/sys.argv[1]
spec=importlib.util.spec_from_file_location('independent_published_layout',base/'r03e_boxes.py')
layout=importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)
xml=gzip.decompress((base/'r02_evidence/S02-source/J053302/actual.xml.gz').read_bytes())
assert sha256(xml).hexdigest()==(base/'r01_first_xml.sha256').read_text().strip()
for tag in sys.argv[2:]:
    p=base/'r03c_data'/tag
    cfg=json.loads((p/'config.json').read_bytes())
    transformed=layout.adapt(xml.decode(),cfg['r03e_boxes']).encode()
    expected=json.loads((p/'files.json').read_bytes())['actual.xml']
    assert sha256(transformed).hexdigest()==expected
    tree=ET.fromstring(transformed)
    bodies=tree.find('worldbody').findall('.//body')
    names={i+1:b.get('name') for i,b in enumerate(bodies)}
    assert names[19]=='ketchup_1_main' and names[21]=='bbq_sauce_1_main'
    assert all('finger' in names[i] for i in (14,15,16,17))
    frames=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    first=next((f for f in frames if f['error']),None)
    pairs=[]
    for g1,g2,a,b,gap,point,normal,active in first['pairs'] if first else []:
        if not ({a,b}&{12,14,15,16,17}):continue
        pairs.append(dict(bodies=[a,b],names=[names[a],names[b]],geoms=[g1,g2],
                          gap_mm=1000*gap,point_m=point,normal=normal,native_type=active))
    result=dict(tag=tag,xml=expected,first_index=first['index'] if first else None,time_s=first['time'] if first else None,pairs=pairs,
                limitation='Exact archived XML, static body preorder; no model compilation, force or simulation replay')
    print(json.dumps(result))
    (Path(os.environ['R04_OUTPUT'])/(tag+'.xmlcontact.json')).write_text(json.dumps(result,indent=2))
