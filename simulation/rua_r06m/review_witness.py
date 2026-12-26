"""E06 deterministic developer positive/negative controls. Not an autonomous policy."""
import base64,json,sys
from time import monotonic_ns
import numpy as np
from rua_r04.carry import Timed,emit
from rua_r05m.simple_framework import SimpleBody
from study import run
from .clip_local_service import Resident
from .continuation import Single
from .history_join import Caller,OUT
from .motion_review import MotionReview,save

TASKS=('Developer instrument: request a sample during the grasp. Tentative subsequent shift is '
       '-25mm along base Y for blue; change to +25mm if the sampled cube is red, ignore the table. '
       'Abstain on unresolved sample or unconfirmed grasp.',
       'Developer instrument: read the actual previous operation; no further movement.')

class Optical(Timed,SimpleBody):
    recording=True

    def sample(self):
        active=(2.50 if self.variant=='late' else 1.50)<=self.d.time<4.
        geom='front_table' if self.variant=='other' else 'block0'
        if not active or self.variant=='same':return super().sample()
        color=self.m.geom(geom).rgba
        old=color.copy()
        color[:3]=[.89,.045,.025]
        try:
            emit(self,'render_only',geom=geom,prior=old.tolist(),rendered=color.tolist())
            super().sample()
        finally:
            color[:]=old

class Fixture(MotionReview,Single):
    sim_class=Optical
    def begin(self,s,h,events):
        h=super().begin(s,h,events)
        s.variant=self.variant
        (OUT/'run').write_text(s.run.name)
        path=s.run/'registration.json'
        data=json.loads(path.read_bytes())
        data.update(model='developer controls, CPU CLIPSeg; synthetic policy and token fields',
            condition=s.variant,schedule=self.review_mode,scoring='no autonomous or training credit')
        path.write_text(json.dumps(data))
        return h


def message(profile,content,call=None):
    msg=dict(role='assistant',content=content)
    if call:msg['tool_calls']=[call]
    return dict(profile=profile,synthetic='fixture wire only; not model usage',capacity=4096,
                usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                choices=[dict(finish_reason='tool_calls' if call else 'stop',message=msg)])

class Professional:
    """See the actual review wire only. No body or experimental condition."""
    def __init__(self,clip):
        self.clip=clip
    def __call__(self,wire):
        assert not wire['tools'] and 'max_tokens' not in wire
        query,label,image=wire['messages'][1]['content']
        source={'label':label['text'],'sim_s':json.loads(query['text'])['sample']['time_s']}
        png=base64.b64decode(image['image_url']['url'].split(',')[1],validate=True)
        result={}
        for name in ('blue cube','red cube'):
            prob,meta=self.clip.query(png,name,source)
            result[name]=dict(pixels=int(np.count_nonzero(prob>=.5)),maximum=float(prob.max()),
                              request=meta['client_request_id'],image_sha256=meta['image_sha256'])
        save(OUT/'professional.json',result)
        return message(wire['profile'],json.dumps(result))

class Driver(Caller):
    def advance(self,data):
        i=self.n
        self.n+=1
        def result(turn):
            row,=[json.loads(m['content']) for m in data['messages'] if m.get('tool_call_id')=='dev-'+str(turn)]
            return row
        def tool(name,**args):
            return message(self.profile,'',dict(type='function',id='dev-'+str(i),
                function=dict(name=name,arguments=json.dumps(args))))
        if i==0:return tool('watch_camera',views=['d415'])
        if i==1:return tool('get_robot_snapshot')
        if i==2:return tool('prepare_grasp_preview',snapshot_id=result(1)['snapshot_id'],view='d415',index=0)
        if i==3:
            return tool('execute_grasp_attempt',preview_id=result(2)['options'][0]['preview_id'],after_operation=0,
                during_motion=dict(reference=result(0)['reference'],after_s=1.40,
                    question='Which cube color is visible? Provide evidence, not a command.',
                    draft='-25 mm along Base Y, not dispatched.'))
        follow=any(m.get('content')==TASKS[1] for m in data['messages'])
        if i==4:
            r=result(3)
            review=r.get('motion_review',{})
            self.last=r.get('operation_number')
            if (r.get('status')=='completed' and review.get('status')=='opinion'
                    and review['prefix_confirmed'] and review['attempt']==r['attempt_id']):
                pixels=json.loads(review['opinion'])
                visible=[q for q,x in pixels.items() if x['pixels']>0]
                if len(visible)==1:
                    delta=.025 if visible[0]=='red cube' else -.025
                    save(OUT/'decision.json',dict(review=review['review_id'],chosen_y_m=delta,
                        source=visible[0],before_y_m=-.025,ns=monotonic_ns(),developer=True))
                    return tool('execute_robot_action',action='move_relative',frame='base',after_operation=self.last,
                        translation_m=[0.,delta,0.],rotation_vector_rad=[0.,0.,0.],
                        assessment=dict(holding_state='candidate',reason='Completed grasp receipt; load unconfirmed'))
            return message(self.profile,'No unique eligible response.')
        if not follow:
            self.last=result(4).get('operation_number',self.last)
            return message(self.profile,'Developer boundary; see physical records.')
        if self.last and not any(m.get('role')=='tool' and int(m['tool_call_id'].split('-')[1])>4
                                 for m in data['messages']):
            return tool('get_operation_status',operation_number=self.last)
        return message(self.profile,'Developer end; no further motion.')


if __name__=='__main__':
    port,variant,mode=sys.argv[1:]
    assert variant in ('cue','other','late','same')
    with Resident(OUT/'professional-service',OUT.name,'cpu',port=int(port)) as clip:
        fixture=Fixture(task=TASKS[0],semantic_port=19152,review_client=Professional(clip),review_mode=mode)
        fixture.variant=variant
        root=run(OUT.name,model=Driver(fixture.profile),experiment=fixture,limit=None,followup_tasks=TASKS[1:])
    ev=json.loads((root/'events.json').read_bytes())
    ops=json.loads((root/'operations.json').read_bytes())
    report=dict(run=root.name,case=variant,mode=mode,termination=ev['termination'],
                reviews=ev.get('motion_reviews',[]),ops=[r['status'] for r in ops],
                developer=True,all_valid=all(c['schema'] for c in ev['calls']))
    save(OUT/'result.json',report)
    print(report,flush=True)
    assert report['termination']=='stop' and report['all_valid'] and len(report['reviews'])==1
