"""Read-only A11 source availability and actual input audit, never resume Agent."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import numpy as np
from PIL import Image
from jsonschema import validate
from rua_r05m.window_review_check import restore
from rua_r05m.views_trial import OptionalViews


def main(root):
    out=Path(os.environ['R04_OUTPUT'])
    event=json.loads((root/'events.json').read_bytes())
    assert event['termination']=='stop'
    policy=OptionalViews('change',semantic_port=0)
    sim=restore(root)
    sim.ops=json.loads((root/'operations.json').read_bytes())
    sim.d=SimpleNamespace(time=event['sim_s'])
    _,api,_,_=policy.setup()
    frames={};tool_availability={};model_images=set();decl=None
    for file in sorted((p for p in root.glob('*.request.json')if p.name.split('.')[0].isdigit()),key=lambda p:int(p.name.split('.')[0])):
        turn=int(file.name.split('.')[0]);wire=json.loads(file.read_bytes())
        by={t['function']['name']:t['function']for t in wire['tools']}
        tool_availability[turn]={n:n in by for n in ['observation_window','snapshot_catalog','review_snapshot','watch_camera']}
        if turn==1:decl=by['observation_window']
        for message in wire['messages']:
            if isinstance(message.get('content'),list):
                for part in message['content']:
                    if part['type']=='image_url':
                        raw=base64.b64decode(part['image_url']['url'].partition(',')[2],validate=True)
                        with Image.open(BytesIO(raw))as image:model_images.add(sha256(np.asarray(image.convert('RGB')).tobytes()).hexdigest())
            elif message.get('role')=='tool':
                data=json.loads(message['content'])
                for frame in data.get('archived_frames',[]):
                    frames.setdefault((frame['snapshot_id'],frame['camera']),turn)
    before=dict(time=sim.d.time,ops=len(sim.ops),snap=sim.snap,
                store_keys=set(sim.cameras_by_id),body_keys=list(sim.memory.body.__code__.co_freevars))
    results={}
    original_call,=[c for c in event['calls']if c['tool']=='observation_window']
    assert original_call['i']==1 and original_call['result']['requested_interval_extends_into_future']is True
    assert original_call['result']['source_kind']=='recorded_view'and original_call['result']['frames']==[]
    for kind in ['recorded_view','snapshot','all']:
        args=dict(start_s=1.,end_s=5.,source_kind=kind,include_images=True)
        validate(args,decl['parameters'])
        policy.validate_arguments(sim,'observation_window',args,policy.tools_for(sim,api))
        response=policy.call(sim,'observation_window',args,None)
        images=policy.images_for(sim,'observation_window',args,response)
        assert not response.get('error')and not response['action_snapshot']and response['dispatch_authorization']is None
        evidence=[]
        for i,row in enumerate(response['frames']):
            raw=base64.b64decode(images[2*i+1]['image_url']['url'].partition(',')[2],validate=True)
            with Image.open(BytesIO(raw))as image:rgb=np.asarray(image.convert('RGB'))
            original=root/(row['snapshot_id']+row['camera']+'.png')
            with Image.open(original)as image:assert np.array_equal(rgb,np.asarray(image.convert('RGB')))
            h=sha256(rgb.tobytes()).hexdigest()
            evidence.append(dict(row,first_actual_index_mention_turn=frames.get((row['snapshot_id'],row['camera'])),
                ever_actual_pixels_sent=h in model_images,decoded_rgb_sha256=h,
                original_png_sha256=sha256(original.read_bytes()).hexdigest()))
            target=out/(row['camera']+'-original.png')
            if target.exists():assert target.read_bytes()==original.read_bytes()
            else:target.write_bytes(original.read_bytes())
        results[kind]=dict(response=response,frames=evidence,image_payload_parts=len(images))
    assert not results['recorded_view']['frames']and len(results['snapshot']['frames'])==2
    assert len(results['all']['frames'])==2
    assert all(r['first_actual_index_mention_turn']==8 and not r['ever_actual_pixels_sent']for r in results['all']['frames'])
    assert all(all(v.values())for t,v in tool_availability.items())
    assert sim.d.time==before['time']and len(sim.ops)==before['ops']and sim.snap==before['snap']and set(sim.cameras_by_id)==before['store_keys']
    result=dict(reviewer='Monitor',run=root.name,original_window_call=original_call,
        actual_tool_availability=tool_availability,counterfactual_reads=results,
        model_calls=0,physical_integrations=0,
        scope='Legal read-only alternatives from the original archived store and actual model schema. No output reinserted into original episode. Empty subscription != absent controller snapshot. Availability/index/pixels/use/recognition/task effect remain separate. Not an independent human interpretation or unique cause of behavior.')
    (out/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('original final recorded_view0; snapshots/all2 valid; indices at8; original pixels never sent')


if __name__=='__main__':main(Path(sys.argv[1]))
