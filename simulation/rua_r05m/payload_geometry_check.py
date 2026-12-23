"""Offline privileged corner geometry and actual observation age; never actor input."""
import itertools,json,os,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

def main(root):
 p=Path(root)/'raw/a7ffc51b554c45a5be01bbd308611ceb';events=list(map(json.loads,(p/'17e346f949be4f35ab077baa8db53d2c.jsonl').read_text().splitlines()));rows=list(map(json.loads,(p/'evaluation/a11.jsonl').read_text().splitlines()));controls=list(map(json.loads,(p/'control/audit.jsonl').read_text().splitlines()));last=controls[-1]['receipt'];before=next(x for x in reversed(rows) if x['key'][0]!=last['execution'] and x['terminal']);contact=next(x for x in rows if x['key'][0]==last['execution'] and x['index']==last['first']['sample']);world=ET.parse(p/'actual.xml').getroot().find('worldbody');bodies=[world]+list(world.iter('body'));geoms=[(b,g) for b in bodies for g in b.findall('geom')]
 def box_vertices(row,body):
  g={19:74,21:93}[body];owner,geom=geoms[g];assert owner is bodies[body] and geom.get('type')=='box' and geom.get('contype','1')!='0';size=np.fromstring(geom.attrib['size'],sep=' ');pos=np.fromstring(geom.attrib['pos'],sep=' ');gq=np.fromstring(geom.attrib['quat'],sep=' ');assert len(size)==len(pos)==3 and len(gq)==4
  q=row['objects'][str(body)]['quat'];R=Rotation.from_quat([*q[1:],q[0]]).as_matrix();rg=Rotation.from_quat([*gq[1:],gq[0]]).as_matrix();local=np.array(list(itertools.product((-1,1),repeat=3)))*size;corners=(local@rg.T+pos)@R.T+row['objects'][str(body)]['xyz'];return dict(body=body,geom=int(g),vertices=corners.tolist(),minimum=corners.min(axis=0).tolist(),maximum=corners.max(axis=0).tolist())
 states=[]
 for label,row in [('before_lower',before),('first_contact',contact)]:
  a,b=box_vertices(row,19),box_vertices(row,21);overlap=np.minimum(a['maximum'],b['maximum'])-np.maximum(a['minimum'],b['minimum']);states.append(dict(stage=label,sim_s=row['time'],yellow=a,blue=b,projected_overlap_m=overlap.tolist(),blue_bottom_minus_yellow_top_m=b['minimum'][2]-a['maximum'][2]))
 assert states[0]['projected_overlap_m'][0]>0 and states[0]['projected_overlap_m'][1]>0 and states[0]['blue_bottom_minus_yellow_top_m']>0
 w=json.loads((p/'55.wire').read_text());pictures=[m['content'] for m in w['messages'] if isinstance(m.get('content'),list)];assert len(pictures)==1 and pictures[0][0]['text'].startswith('Historical capture, not current. ');meta=json.loads(pictures[0][0]['text'].split('Historical capture, not current. ',1)[1]);assert meta['body']['steps']==214 and meta['body']['time']<before['time']
 receipt=json.loads(w['messages'][-1]['content']);receipt=receipt.get('receipt',receipt);assert receipt['body']['steps']==226 and receipt['body']['time']==before['time'] and receipt['body']['id']!=meta['body']['id']
 assert 'observe' in {x['function']['name'] for x in w['tools']}
 p13=next(x['record'] for x in events if x['kind']=='workspace_plan' and x.get('record',{}).get('ref')=='p13');assert p13['args']['frame']=='world_delta' and p13['args']['xyz_m']==[0,.07,0] and p13['prediction']['peak']['palm']==0 and p13['prediction']['peak']['finger']==462
 c=json.loads((p/'55.response').read_text())['choices'][0]['message']['tool_calls'][0];assert c['function']['name']=='lower_until_support'
 out=dict(contributor='Monitor',peer_fixed='0feb4804785a34234fbe503edc059785a67969f4',offline_states=states,original55_visible_capture=meta,actual_latest_body_in_input=receipt['body'],sim_age_s=before['time']-meta['body']['time'],steps_after_capture=before['index'],actual_legal_observe_offered=True,actual_p13_args=p13['args'],actual_p13_peak=p13['prediction']['peak'],actual55_args=json.loads(c['function']['arguments']),model_calls=0,physical_integrations=0,scope='Eight explicit original XML collision-box corners (geom74/93 independently bound to actual contact/body identity in P67) transformed independently from original a11 body pose including local geom transform, without step/integration. AABB is offline geometric explanation, not exact collision or permission/force. Original contact independently in P67; current body receipt and explicitly historical images distinguish time. No evidence one fresh image alone would change decision. High translation preview does not cover later payload lowering; missing payload model is not by itself proof task impossible or cognition sole cause.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('changed-world corner geometry and actual historical-image/current-body timing independently reconciled')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
