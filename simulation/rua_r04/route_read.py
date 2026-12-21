"""Independent endpoint and path-equality arithmetic on archived actual traces."""
import json,os,gzip
from hashlib import sha256
from xml.etree import ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r04.peer_process import ledger
from rua_r04.peer_ledger import one

root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources/419955d/r03c_data'
out=Path(os.environ['R04_OUTPUT'])
traces={}
xmlroot=root.parent
raw=gzip.decompress((xmlroot/'r02_evidence/S02-source/J053302/actual.xml.gz').read_bytes())
assert sha256(raw).hexdigest()==(xmlroot/'r01_first_xml.sha256').read_text().strip()
xml=ET.fromstring(raw)
parents={c:p for p in xml.iter() for c in p}
node=xml.find(".//site[@name='gripper0_grip_site']")
local=Rotation.identity()
chain=[]
while node.get('name')!='robot0_right_hand':
    assert node.tag in ('body','site') and not node.findall('joint') and not node.findall('freejoint')
    assert not any(k in node.attrib for k in ('euler','axisangle','xyaxes','zaxis'))
    q=list(map(float,node.get('quat','1 0 0 0').split()))
    chain.append(dict(name=node.get('name'),quat_wxyz=q))
    local=Rotation.from_quat(np.roll(q,-1))*local
    node=parents[node]
for tag in ('R04S91','R04S92','R04S93','R04S94'):
 log,files,cmds,rows,ends,loads,trace=ledger(root/tag)
 traces[tag]=trace
 last=rows[-1];goal=cmds[-1]['cmd']
 assert not list((root/tag).glob('*.response'))
 assert all(c['receipt']['status']=='segment_finished' and not c['error'] and not c['errors'] for c in cmds)
 assert not any(r['error'] or r['fingers'] for r in rows)
 dispatch=[e for e in log if e['kind']=='dispatch']
 assert len(dispatch)==len(cmds)-1
 for event,cmd in zip(dispatch,cmds[1:]):
  assert event['cmd']==cmd['cmd'] and event['execution']==cmd['receipt']['execution']
 terminal=one(log,'end')
 assert not terminal['locked'] and not terminal['unknown']
 pos=float(np.linalg.norm(np.subtract(last['tcp'],goal['xyz']))*1000)
 rot=float((Rotation.from_matrix(np.array(last['basis']).reshape(3,3))*local.inv()*Rotation.from_quat(goal['quat']).inv()).magnitude())
 pose_step=(np.linalg.norm(np.subtract(rows[-1]['tcp'],rows[-26]['tcp']))*20000)
 r=dict(tag=tag,steps=cmds[-1]['end'],model_requests=0,dispatches=len(dispatch),position_error_mm=pos,
        rotation_error_rad=rot,terminal_facts=last['facts'],final_50ms_tcp_average_mm_s=pose_step,
        orientation_source='site xmat transformed by actual fixed chain to robot0_right_hand',fixed_chain=chain,
        source_xml_sha256=sha256(raw).hexdigest(),last_requested=goal,first_scan_s=rows[0]['time'],last_scan_s=last['time'])
 if tag=='R04S93':assert goal['hold_steps']==12 and cmds[-1]['start']==57 and cmds[-1]['end']==69
 searches=[e for e in log if e['kind']=='delegate_search']
 if tag=='R04S94':
  assert searches and all(e.get('executed') is False for e in searches)
  r['static_searches']=searches
  assert all(log.index(e)<log.index(dispatch[0]) for e in searches)
 print(tag,r['steps'],len(dispatch),round(pos,6),round(rot,8),round(pose_step,5))
 (out/(tag+'.json')).write_text(json.dumps(r,indent=2,allow_nan=False))
assert traces['R04S91']==traces['R04S94']
assert traces['R04S92']==traces['R04S93'][:57]
print('S91==S94 entire actual trace; S92==S93 first 57 steps')
