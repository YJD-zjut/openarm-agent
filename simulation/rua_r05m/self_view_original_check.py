"""Original A14 input/effect accounting; does not auto-score model reasoning."""
import base64,hashlib,io,json,os
from pathlib import Path
from PIL import Image

def main(root,post):
    root=Path(root);post=Path(post);load=lambda p:json.loads(p.read_bytes());ev=load(root/'events.json');audit=load(post/'audit.json')
    assert ev['termination']=='stop' and len(ev['requests'])==2 and len(ev['calls'])==1 and ev['calls'][0]['tool']=='get_robot_snapshot' and load(root/'operations.json')==[]
    total=sum(x['usage']['total_tokens'] for x in ev['requests']);assert total==17107==audit['known_tokens'] and not audit['usage_unknown_requests']
    w=load(root/'1.request.json');call=load(root/'0.response.json')['choices'][0]['message']['tool_calls'][0]
    result=next(json.loads(m['content']) for m in w['messages'] if m.get('tool_call_id')==call['id']);assert result==ev['calls'][0]['result'];sid=result['snapshot_id']
    names=[x['function']['name'] for x in w['tools']];assert {'body_geometry','segment_view','measure_grasp_axes'}<=set(names)
    pixels=[]
    for m in w['messages']:
        if not isinstance(m.get('content'),list):continue
        for i,x in enumerate(m['content']):
            if x.get('type')!='image_url':continue
            camera=m['content'][i-1]['text'];raw=base64.b64decode(x['image_url']['url'].split(',',1)[1]);local=(root/(sid+camera+'.png')).read_bytes()
            with Image.open(io.BytesIO(raw)) as a,Image.open(io.BytesIO(local)) as b:assert a.convert('RGB').tobytes()==b.convert('RGB').tobytes()
            pixels.append(dict(camera=camera,png_sha256=hashlib.sha256(local).hexdigest()))
    assert {x['camera'] for x in pixels}=={'d415','d435'}
    desc=next(x['function']['description'] for x in w['tools'] if x['function']['name']=='prepare_grasp_preview');assert '36–78mm' in desc
    answer=load(root/'1.response.json')['choices'][0]['message']['content'];assert '36-78mm' in answer and '向下' in answer
    window=load(root/'window.json');assert abs(window['T1']['t']-ev['sim_s'])<1e-9 and window['T2']['t']>window['T1']['t']
    releases=[json.loads(s) for s in (post/'release-results.jsonl').read_text().splitlines()];assert len(releases)==2 and all(not x['still_present'] for x in releases)
    report=dict(contributor='Monitor',run=root.name,frozen=load(root/'self-view-protocol.json')['source'],requests=2,total_tokens=total,selected_tools=['get_robot_snapshot'],offered_specialized_tools=['body_geometry','segment_view','measure_grasp_axes'],original_images_delivered=pixels,current_measurement=result,compatibility_description_at_decision=desc,final_answer=answer,agent_dispatched_operations=0,agent_decision_sim_s=ev['sim_s'],posthoc_hold_sim_s=window['T2']['t']-window['T1']['t'],resource_releases=releases,model_calls=0,physical_integrations=0,scope='Readonly accounting of already completed A14. Actual initial snapshot already contains Self axes/slides; non-use of body_geometry is not absence of Self evidence. Compatibility range is not measured hardware aperture. Axis wording and handling interpretation require analysis/human realism review; not automatic success/failure or learning labels. Passive final hold is separated from Agent actions.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('A14 original pixels, Self receipt, costs, zero dispatched actions and releases reconciled')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
