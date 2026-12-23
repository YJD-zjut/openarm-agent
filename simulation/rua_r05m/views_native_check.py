"""Developer native assembly check. No model, segmentation, or motor request."""
import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from jsonschema import validate
import numpy as np

from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.new_task import NewTask
from rua_r05m.views_trial import ResearchViews
from rua_r05m.measured_transfer import stamp


class Baseline(BodyGeometryView,NewTask):pass


def main():
    registrations={}
    for key in ('R05N01','R05N02'):
        old=Baseline(key,semantic_port=0)
        new=ResearchViews(key,semantic_port=0)
        a,b=old.setup(),new.setup()
        assert (a[0],a[2:],old.system,old.sim_class)==(b[0],b[2:],new.system,new.sim_class)
        before={t['function']['name']:t for t in a[1]}
        after={t['function']['name']:t for t in b[1]}
        assert len(after)==len(b[1])and set(after)-set(before)=={'recorded_motion_hypotheses'}
        assert all(before[n]==after[n]for n in before if n!='observation_window')
        assert b[3]is None
        registrations[key]=dict(config=b[0],user_task=b[2],system=new.system,
                                original_tools=list(before),new_tools=list(after),budget=b[3])
    policy=ResearchViews('R05N01',semantic_port=0)
    cfg,api,prompt,budget=policy.setup()
    sim=policy.sim_class(cfg)
    policy.started(sim)
    result=dict(contributor='Monitor',actor='developer interface diagnostic',
                registrations=registrations,vlm_calls=0,sam_calls=0,actual_actions=0,
                run=sim.run.name,calls=[])
    events=dict(calls=[],observations=[],search=[])
    def call(name,**args):
        tools=policy.tools_for(sim,api)
        policy.validate_arguments(sim,name,args,tools)
        declaration,=[t['function']for t in tools if t['function']['name']==name]
        validate(args,declaration['parameters'])
        reply=policy.call(sim,name,args,events)
        images=policy.images_for(sim,name,args,reply)
        result['calls'].append(dict(tool=name,args=args,result=deepcopy(reply),images=len(images)))
        return reply,images
    try:
        opened,_=call('get_robot_snapshot',record_views=['d415','d435'])
        sid=opened['snapshot_id'];ref=opened['recording']['reference']
        before=stamp(sim)
        geometry,_=call('body_geometry')
        state,_=call('execution_state')
        embodied,_=call('embodied_evidence',snapshot_id=sid)
        old_index,_=call('observation_window',start_s=0.,end_s=float(sim.d.time))
        pixels,packets=call('observation_window',start_s=0.,end_s=float(sim.d.time),include_images=True)
        assert len(packets)==2*len(pixels['frames'])and len(pixels['frames'])>=4
        for i,row in enumerate(pixels['frames']):
            raw=base64.b64decode(packets[2*i+1]['image_url']['url'].partition(',')[2],validate=True)
            assert hashlib.sha256(raw).hexdigest()==row['image_sha256']
        history,_=call('recorded_motion_hypotheses',reference=ref,start_revision=1,through_revision=2,
                       center_base_m=[0.,0.,0.],radius_m=.01)
        assert len(history['rows'])==1 and history['physical_identity']is None
        assert geometry['sim_s']==state['sim_s']==embodied['measurement']['time_s']==float(sim.d.time)
        assert history['rows'][0]['sim_s']==sim.d.time
        assert stamp(sim)==before
        # This is a rejected API request, not a closed gripper or motor action.
        rejected,_=call('execute_robot_action',action='gripper',arm='right',
            assessment=dict(holding_state='empty',reason='Developer missing-reference negative control',
                            ready_to_close=True,concrete_blockers=[]),
            after_operation=0,gripper_command='close',snapshot_id=sid,contact_ref='missing')
        assert rejected['dispatched']is False and rejected['error']=='missing_current_reference'
        assert rejected['contact_reference_state']['reference_present']is False
        assert rejected['contact_reference_state']['dispatch_authorization']is None
        assert stamp(sim)==before
        # No new action privilege arises from a historical image or estimate.
        assert not history['action_snapshot']and history['dispatch_authorization']is None
        for name,args in [('body_geometry',dict(slide_m=.012)),
                          ('recorded_motion_hypotheses',dict(reference=ref,start_revision=1,
                            through_revision=2,center_base_m=[0,0,0],radius_m=-1))]:
            try:call(name,**args)
            except Exception as exc:result.setdefault('schema_rejections',[]).append(type(exc).__name__)
            else:raise AssertionError('invalid arguments accepted')
        assert stamp(sim)==before
        result.update(all_measured_state_unchanged=True,initialized_sim_s=float(sim.d.time),
            operation_count=len(sim.ops),optical_queries=len(pixels['frames']),
            scope='450 native initial substeps then read-only assembly and one pre-dispatch refusal. '
                  'No new motion, VLM delivery, SAM deployment, autonomous choice or policy benefit. '
                  'semantic_port=0 deliberately unused in this local diagnostic.')
        (Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
        print('native optional views, original tools/goals/guards, exact pixels and refused-close feedback verified')
    finally:sim.close()


if __name__=='__main__':main()
