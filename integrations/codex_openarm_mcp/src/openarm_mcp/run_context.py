"""Small per-server reference resolver; no scheduler, model calls or robot I/O."""
from copy import deepcopy
from .errors import AdapterError


class RunContext:
    def __init__(self,store):
        self.store=store;self.task_goal=None;self.prepared={};self.prepared_snapshots={}
        self.previews={}
        self.superseded_approaches=set()

    def bind_observation(self,args,reader):
        """Agent supplies semantics; the existing reader binds exact revisions.

        Never reuse a previous image's visibility or closure assessment.
        """
        observation=args.pop('task_observation',None)
        if observation is None:return
        from jsonschema import validate,ValidationError
        try:validate(observation,task_observation_schema())
        except ValidationError as error:raise AdapterError('invalid_task_assessment','Use task_observation.task_goal and per-camera target_assessments with target_visible/reason.') from error
        if reader is None:raise AdapterError('skill_reader_required','Current visual task binding is unavailable.')
        for camera,assessment in observation['target_assessments'].items():
            reader.call('get_available_skills',{'snapshot_id':args['snapshot_id'],
                'task_goal':observation['task_goal'],'target_assessment':{
                    'camera_name':camera,'revision':self.store.get(args['snapshot_id'])['frames'].get(camera,{}).get('revision'),
                    **assessment}})
        self.task_goal=observation['task_goal']

    def bind_preview(self,args):
        if 'preview_id' in args or args.get('skill')!='approach':return
        choices=self.previews.get(args['snapshot_id'],set())
        if len(choices)==1:args['preview_id']=next(iter(choices))
        elif len(choices)>1:raise AdapterError('preview_selection_required','Multiple target/strategy previews exist for this snapshot; select preview_id explicitly.')

    def invalidate_manipulation(self):
        self.prepared.clear();self.prepared_snapshots.clear();self.previews.clear()

    def supersede_approach(self, reader):
        """Comparison can update the scene even if no new bundle is produced."""
        old = self.prepared.pop('approach', None)
        self.prepared_snapshots.pop('approach', None)
        if old:
            self.superseded_approaches.add(old)
        if getattr(reader, "prepared_contexts", None):
            for sid, prepared in list(reader.prepared_contexts.items()):
                if prepared.get('skill') == 'approach':
                    self.superseded_approaches.add(prepared['bundle_id'])
                    del reader.prepared_contexts[sid]

    def resolve(self,name,arguments):
        args=deepcopy(arguments)
        references=('get_available_skills','validate_skill_proposal','prepare_grasp_preview','prepare_skill_execution','execute_grasp_attempt','execute_robot_action')
        if name in references and 'snapshot_id' not in args:args['snapshot_id']=self.store.latest_id()
        if name=='get_available_skills':
            if args.get('task_goal'):self.task_goal=args['task_goal']
            elif 'target_assessment' in args and self.task_goal:args['task_goal']=self.task_goal
            if 'target_assessment' in args:
                assessment=args['target_assessment'];snap=self.store.get(args['snapshot_id'])
                camera=assessment.get('camera_name')
                if camera in snap['frames']:assessment.setdefault('revision',snap['frames'][camera].get('revision'))
        if name in ('prepare_skill_execution','execute_grasp_attempt'):
            if 'preview_id' not in args:
                ids=args.get('candidate_ids',[args.get('candidate_id')])
                prefixes={c.rsplit(':',1)[0] for c in ids if isinstance(c,str) and ':' in c}
                if len(prefixes)==1 and all(isinstance(c,str) and ':' in c for c in ids):args['preview_id']=next(iter(prefixes))
            if type(args.get('assessment')) is not dict:raise AdapterError('invalid_arguments','A visual assessment is required.')
            snap=self.store.get(args['snapshot_id']);args['assessment'].setdefault('revisions',
                {c:f.get('revision') for c,f in snap['frames'].items()})
        if name=='validate_skill_proposal':
            snap=self.store.get(args['snapshot_id'])
            args.setdefault('revisions',{c:f.get('revision') for c,f in snap['frames'].items()})
            sources={f.get('source') for f in snap['frames'].values()}
            if len(sources)==1:args.setdefault('source',next(iter(sources)))
        if name=='execute_skill' and isinstance(args.get('bundle_id'), str) and args['bundle_id'] in self.superseded_approaches:
            raise AdapterError('superseded_approach','A later planning request superseded this approach. Prepare again.')
        if name=='execute_skill' and 'bundle_id' not in args:
            bundle=self.prepared.get(args.get('skill'))
            if not bundle:raise AdapterError('prepared_bundle_required','Prepare this skill in the current MCP session first.')
            args['bundle_id']=bundle
        return args

    def record(self,name,args,body):
        if name=='prepare_grasp_preview' and body.get('candidate_generated') and body.get('preview_id'):
            self.previews.setdefault(args['snapshot_id'],set()).add(body['preview_id'])
            if len(self.previews)>8:self.previews.pop(next(iter(self.previews)))
        if name=='prepare_skill_execution' and body.get('status')=='prepared':
            result=body['result'];self.prepared[result['skill']]=result['bundle_id']
            self.prepared_snapshots[result['skill']]=args['snapshot_id']
        if name=='execute_skill':self.prepared.pop(args.get('skill'),None)


def task_observation_schema():
    assessment={'type':'object','additionalProperties':False,'required':['target_visible','reason'],
        'properties':{'target_visible':{'type':'boolean'},'reason':{'type':'string','minLength':1,'maxLength':2048}}}
    return {'type':'object','additionalProperties':False,'required':['task_goal','target_assessments'],
        'properties':{'task_goal':{'type':'string','minLength':1,'maxLength':2048},
            'target_assessments':{'type':'object','minProperties':1,'additionalProperties':False,
                'properties':{'d415':deepcopy(assessment),'d435':deepcopy(assessment)}}}}


class ToolTiming:
    """One JSONL per MCP process, not an API billing/monitoring system."""
    def __init__(self):
        import time
        from uuid import uuid4
        from pathlib import Path
        self.task_id=uuid4().hex;self.started_ns=time.time_ns();self.counts={}
        self.path=Path(__file__).resolve().parents[2]/'runtime/task_logs'/(self.task_id+'.jsonl')

    def record(self,name,args,start,end,result):
        import json,time
        key=json.dumps({'tool':name,'args':args},sort_keys=True)
        repeated=self.counts.get(key,0);self.counts[key]=repeated+1
        body=result.structured_content or {}
        row={'task_id':self.task_id,'task_process_started_unix_ns':self.started_ns,
            'tool':name,'start_monotonic_s':start,'end_monotonic_s':end,'elapsed_s':end-start,
            'recorded_unix_ns':time.time_ns(),'repeat_identical_call_count':repeated,
            'status':body.get('status'),'error':body.get('error'),'producer_seconds':body.get('seconds'),
            'snapshot_id':body.get('snapshot_id'),'reused_preview':body.get('reused_preview',False),
            'structured_text_bytes':len(json.dumps(body,ensure_ascii=False).encode()),
            'content_text_bytes':sum(len(c.text.encode()) for c in result.content if getattr(c,'type',None)=='text'),
            'image_content_count':sum(getattr(c,'type',None)=='image' for c in result.content),
            'api_request_seconds':None,'api_request_count':None,
            'api_metrics_scope':'not observed by MCP; do not infer from tool count'}
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open('a') as stream:stream.write(json.dumps(row)+'\n')
