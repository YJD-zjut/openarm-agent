"""Qwen closed-loop read-only perception trial over actual fresh sim captures."""
import argparse,base64,hashlib,json,time,uuid,urllib.request
from pathlib import Path
import cv2,numpy as np
from rua_perception.observation import Identity,Observation

def run(capture,output,*,evidence_labels=False,professional=False,metric_task=False):
 root=Path(output)/('DM-agent-'+uuid.uuid4().hex);root.mkdir(parents=True)
 data=np.load(capture);sha=hashlib.sha256(Path(capture).read_bytes()).hexdigest();views={};time_s=float(data['time'])
 def picture(rgb):return dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(cv2.imencode('.png',rgb[:,:,::-1])[1]).decode()))
 for c in ('d415','d435'):
  views[c]=Observation(Identity(sha,sha,c,time_s,'world',str(capture)),data[c],data[c+'_z'],data[c+'_K'],data[c+'_T'],dict(state_id=sha,time_s=time_s))
 tool=dict(type='function',function=dict(name='inspect_region',description='Inspect caller-selected native-pixel RGB-D region, optionally extracting foreground geometry using GrabCut. Native pixels only; no new viewpoint or capture. Coordinates x right/y down. Geometry is visible surface, not full object or grasp pose.',parameters=dict(type='object',properties=dict(camera=dict(type='string',enum=['d415','d435']),box=dict(type='array',items=dict(type='integer'),minItems=4,maxItems=4),geometry=dict(type='boolean')),required=['camera','box','geometry'],additionalProperties=False)))
 messages=[dict(role='system',content='You control only read-only perception tools for an OpenArm simulation. Identify visible tabletop objects and their spatial relations from evidence. You may inspect any native ROI or stop when evidence suffices. Do not infer actual gripping, hidden sizes or safety from geometry. Tool segmentation is not semantic truth. Images are fixed captures at stated time; tool calls do not move or advance physics.'),dict(role='user',content=[dict(type='text',text='Describe the visible tabletop objects, their colors and relative arrangement. If useful, inspect chosen regions and report approximate visible geometry, with uncertainties. D415 first, D435 second; each 640x480, captured at '+str(time_s)+' simulation seconds. Do not count robot parts as tabletop objects.'),picture(data['d415']),picture(data['d435'])])]
 if metric_task:
  messages[1]['content'][0]['text']='For each visible tabletop item estimate its visible surface centroid in world metres and compare their positions. Explain which image evidence supports each association. Abstain where evidence is inadequate. Ignore robot components. D415 then D435, 640x480 at '+str(time_s)+' simulation seconds.'
 (root/'protocol.json').write_text(json.dumps(dict(capture=str(capture),capture_sha256=sha,model='Qwen3.5-4B',worker_revision='851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a',condition='read-only static capture, no motion, no object truth in policy',max_turns=12,metric_task=metric_task,professional=professional,evidence_labels=evidence_labels,scope='diagnostic resource bound, not body or cognitive limit'),indent=2))
 tools=[tool]
 if professional:
  from rua_perception.professional import delegate,TOOL
  tools.append(TOOL)
 events=[]
 for turn in range(1,13):
  wire=dict(messages=messages,tools=tools);raw=json.dumps(wire).encode();(root/f'{turn}.wire').write_bytes(raw)
  started=time.monotonic()
  try:
   response=json.load(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:18439/infer',data=raw,headers={'Content-Type':'application/json'}),timeout=300))
  except Exception as e:
   events.append(dict(turn=turn,error=str(e),outcome='request_unknown_no_retry'));break
  (root/f'{turn}.response').write_text(json.dumps(response));events.append(dict(turn=turn,seconds=time.monotonic()-started,usage=response.get('usage'),error=response.get('error')))
  if response.get('error'):break
  message=response['choices'][0]['message'];messages.append(message);calls=message.get('tool_calls',[])
  if not calls:break
  for call in calls:
   try:
    args=json.loads(call['function']['arguments']);o=views[args['camera']]
    if professional and call['function']['name']=='segment':
     result,overlay=delegate(o,args['queries'],root/f'segment-{turn}-{len(events)}')
     image=picture(overlay);extra_image=None
    elif call['function']['name']=='inspect_region':
     roi=o.region(args['box']);result=dict(source=roi['source'],source_box=roi['source_box'],new_information=roi['new_information'],sampling=roi['sampling'])
     if args['geometry'] and evidence_labels:
      linked=o.region_evidence(args['box']);overlay=linked.pop('region_overlay_rgb');result.update(linked);result['annotation']=linked['overlay_meaning']
     elif args['geometry']:
      seg=o.segment_region(args['box']);result['backend']=seg['backend'];result['regions']=[]
      for inst in seg['instances']:
       try:result['regions'].append(dict(features=inst['features'],geometry=o.geometry(inst['mask'])['geometry']))
       except ValueError as e:result['regions'].append(dict(error=str(e)))
     image=picture(roi['rgb']);extra_image=picture(overlay) if args['geometry'] and evidence_labels else None;result['image_note']='native ROI image attached in next user message'
    else:raise ValueError('unknown_tool')
   except Exception as e:result=dict(error=str(e));image=None;extra_image=None
   events.append(dict(turn=turn,call_id=call['id'],arguments=call['function']['arguments'],result=result));messages.append(dict(role='tool',tool_call_id=call['id'],content=json.dumps(result)))
   if image:messages.append(dict(role='user',content=[dict(type='text',text='Requested image from original capture, no new view. R labels identify masks only, not objects.'),image]+([extra_image] if extra_image else [])))
 (root/'events.json').write_text(json.dumps(events,indent=2));print(root,flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('capture');p.add_argument('output');p.add_argument('--professional',action='store_true');p.add_argument('--metric-task',action='store_true');a=p.parse_args();run(a.capture,a.output,evidence_labels=a.professional,professional=a.professional,metric_task=a.metric_task)
