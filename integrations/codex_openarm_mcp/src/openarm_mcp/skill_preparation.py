"""Fixed no-motion producer for continuation bundles; no model TCP coordinates."""
import json
import re
import subprocess
from .contracts import execution_process_scope
from .errors import AdapterError
from .skill_execution import ROOT,RUNNER


def schema():
    return {'type':'object','required':['skill','snapshot_id','assessment'],
        'additionalProperties':False,'properties':{
        'skill':{'type':'string','enum':['move_to_observation_pose','approach','visual_align','grasp','lift','retreat_for_observation']},
        'parent_bundle_id':{'type':'string','pattern':'^[a-zA-Z0-9_-]{1,80}$'},
        'snapshot_id':{'type':'string'},
        'retreat_mode':{'type':'string','enum':['support_normal','reverse_approach'],'default':'support_normal','description':'Program computes distance from existing pregrasp clearance and current FK; never supply coordinates.'},
        'compare_only':{'type':'boolean','default':False,'description':'Approach only. Compare selected candidate_ids from one preview, optionally across strategies. May update scene. No execution bundle. Re-prepare the chosen ID with fresh evidence.'},
        'search_mode':{'type':'string','enum':['representative','exhaustive'],'default':'representative','description':'Representative covers both allowed faces and distinct directions first, then searches remaining permitted candidates within the budget. Failure is numerical evidence, never a global infeasibility proof.'},
        'search_scope':{'type':'string','enum':['selected','task','remaining'],'default':'selected','description':'selected searches ONLY explicit IDs. task permits both faces and all candidates satisfying task_constraints in this preview; IDs are preferences. remaining searches only unchecked IDs within current constraints after prior same-snapshot planning. Inherits the previous constraints unless narrowed.'},
        'task_constraints':{'type':'object','additionalProperties':False,'properties':{
            'face_pairs':{'type':'array','minItems':1,'items':{'enum':['major','minor']}},
            'strategies':{'type':'array','minItems':1,'items':{'enum':['top_down','side','oblique']}},
            'minimum_tilt_deg':{'type':'number','minimum':0,'maximum':90},
            'maximum_tilt_deg':{'type':'number','minimum':0,'maximum':90},
            'pose_estimates':{'type':'array','minItems':1,'items':{'enum':['raw','support_constrained']}}}},
        'search_budget_seconds':{'type':'number','exclusiveMinimum':0,'maximum':600,'default':90},
        'preview_id':{'type':'string'},'candidate_id':{'type':'string'},
        'candidate_ids':{'type':'array','minItems':1,'uniqueItems':True,'items':{'type':'string'},
            'description':'Optional ordered alternatives from the SAME preview instead of candidate_id. Program runs original preparation in your priority order and returns the first fully passing candidate, with exact failures for earlier candidates. No extra model loop or generated coordinates.'},
        'assessment':{'type':'object','required':['revisions','target_still_applicable','reason'],
            'additionalProperties':False,'properties':{
                'revisions':{'type':'object','additionalProperties':{'type':'string'}},
                'target_still_applicable':{'type':['boolean','null'],'description':'true=verified from cited evidence, false=contradicted, null=unknown; unknown returns no-motion review, never grants execution.'},'reason':{'type':'string','minLength':1,'maxLength':2048},
                'grasp_confirmed':{'type':'boolean','description':'Visual evidence for existing SceneManager attachment; never infer from gripper stall alone.'},
                'candidate_carry_supported':{'type':'boolean','description':'Current visual/model evidence supports a candidate carried-object hypothesis after an actual contact_candidate receipt. Not grasp confirmation; original lift collision checks still required.'},
                'grasp_ready':{'type':'boolean'},'concrete_blockers':{'type':'array','items':{'type':'string'}},
                'two_jaw_geometry_verified':{'type':'boolean',
                    'description':'Original prerequisite: evidence supports BOTH jaw geometry, not simultaneous image visibility of both fingers. The open right finger is normally hidden; use measured slide, paired FK, nominal two-finger envelopes and dual RGB-D target evidence. Prediction is not observed contact. Never set true solely to pass.'}}}}}


def metadata(value):
    if isinstance(value,dict):return {k:metadata(v) for k,v in value.items() if not isinstance(v,(bytes,bytearray))}
    if isinstance(value,list):return [metadata(v) for v in value]
    return value


class SkillPreparation:
    def __init__(self,store,skill_reader=None,armed=False,grasp_preview=None):
        self.store=store;self.skill_reader=skill_reader;self.armed=armed;self.grasp_preview=grasp_preview
        self.evaluated={}
        self.coverage_constraints={}
        self.failed_candidates={}
        self.equivalent_candidates={}

    def record_coverage(self, data, output):
        """Separate already assessed options from hard failures and executable bundles."""
        from .candidate_scope import alternative_review
        preview = data['preview']
        key = (data['snapshot']['snapshot_id'], preview.get('preview_id'))
        seen = self.evaluated.setdefault(key, set())
        self.coverage_constraints[key] = dict(data.get('task_constraints', {}))
        if len(self.evaluated)>8:
            oldest = next(iter(self.evaluated))
            self.evaluated.pop(oldest)
            self.coverage_constraints.pop(oldest, None)
        for row in output.get('checked', []):
            if row.get('id') and row.get('error') != 'search_budget_exhausted':
                seen.add(row['id'])
        seen.update(output.get('checked_candidate_ids', []))
        selected = (output.get('nominal_finger_table') or {}).get('candidate_id')
        if selected:
            seen.add(selected)
        if output.get('status') not in ('prepared', 'compared'):
            return
        review = alternative_review(preview, data.get('task_constraints', {}),
                                    seen | self.searched_ids(key), self.grasp_preview)
        output['alternative_review'] = review
        if review['remaining_count']:
            output['next_step'] = (
                'Review actual evidence and nominal distances. If this option is unsuitable, '
                'consider other IDs before concluding the task is blocked. For two or more '
                'use prepare_skill_execution(skill=approach, compare_only=true, '
                'search_scope=selected, candidate_ids=[...]) with current assessment. '
                'Or use search_scope=remaining to search only unchecked '
                'IDs only. For a compared choice, prepare its ID directly with selected scope. '
                'A new preparation supersedes the old bundle. '
                'Comparisons require separate preparation before execution. '
                'Stop for unsafe or uncertain execution. Never replay a motion.')

    def searched_ids(self,key):
        return self.failed_candidates.get(key,set()) | self.equivalent_candidates.get(key,set())
    def call(self,args):
        from jsonschema import validate,ValidationError
        try:validate(args,schema())
        except ValidationError as error:
            path='.'.join(map(str,error.absolute_path)) or 'request'
            if error.validator=='required':
                detail='required fields: '+', '.join(error.validator_value)
            elif error.validator=='additionalProperties' and isinstance(error.instance,dict):
                detail='unexpected fields: '+', '.join(sorted(set(error.instance)-set(error.schema.get('properties',{}))))
            else:detail='constraint: '+str(error.validator)
            raise AdapterError('invalid_arguments',path+'; '+detail+'; correct parameters without recapturing observations.'+(' For lift candidate carry use assessment.candidate_carry_supported only when current visual/model evidence and the real contact_candidate receipt support it; not grasp_confirmed.' if args.get('skill')=='lift' else '')) from error
        if args.get('search_scope')=='remaining' and args['skill']!='approach':
            raise AdapterError('invalid_arguments','Remaining candidates apply only to approach.')
        if args.get('compare_only') and (args['skill']!='approach' or args.get('search_scope','selected')!='selected' or len(args.get('candidate_ids',[]))<2):
            raise AdapterError('invalid_arguments','Compare approach with at least two candidate_ids and selected scope.')
        snap=self.store.get(args['snapshot_id'])
        if not snap['frames'] or any(f.get('source')!='robot_bridge' for f in snap['frames'].values()):
            raise AdapterError('live_snapshot_required','Replay cannot prepare a physical continuation.')
        revisions={c:f.get('revision') for c,f in snap['frames'].items()}
        if args['assessment']['revisions']!=revisions:
            raise AdapterError('assessment_revision_mismatch','Assessment must reference every captured camera revision.')
        if args['assessment']['target_still_applicable'] is not True and args['skill']!='retreat_for_observation':
            return self.review(snap,args['assessment'])
        parent=args.get('parent_bundle_id')
        if parent is None:
            if self.skill_reader is None:raise AdapterError('parent_receipt_required','Current executor receipt is unavailable.')
            stage=self.skill_reader.stage_evidence.current(snap)
            parent=stage.get('receipt',{}).get('bundle_id')
            if not parent and args['skill']=='move_to_observation_pose' and stage.get('phase')=='global':parent='startup'
            if not parent:raise AdapterError('parent_receipt_required','No current executor parent is available.')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',parent):raise AdapterError('invalid_parent','Invalid receipt identity.')
        payload={'skill':args['skill'],'parent_bundle_id':parent,
                 'snapshot':metadata(snap),'assessment':args['assessment'],'allow_scene_update':self.armed}
        if args['skill']=='retreat_for_observation':
            if not self.armed:raise AdapterError('armed_preparation_required','Recovery planning uses the current production collision scene; no motion is sent.')
            if self.skill_reader is None:raise AdapterError('skill_reader_required','Current task evidence is required.')
            catalog=self.skill_reader.call('get_available_skills',{'snapshot_id':args['snapshot_id']})
            context=catalog.get('task_context') or {}
            assessments=context.get('visual_assessments') or {'current':context.get('visual_assessment',{})}
            if not any(a.get('target_visible') is True for a in assessments.values()):raise AdapterError('current_target_assessment_required','Identify the displaced target in a current captured camera before recovery preparation.')
            payload['retreat_mode']=args.get('retreat_mode','support_normal')
            if args.get('preview_id'):
                saved=self.grasp_preview.previews.get(args['preview_id']) if self.grasp_preview else None
                if not saved or saved[0].get('snapshot_id')!=snap['snapshot_id']:raise AdapterError('preview_snapshot_mismatch','Recovery geometry must belong to this new snapshot.')
                if saved[0].get('candidate_generated'):
                    payload['retreat_target_surface']=saved[0]['geometry_evidence']['surface']
                    payload['retreat_target_provenance']=saved[0].get('provenance',{})
        if args['skill'] in ('move_to_observation_pose','approach'):
            if not self.armed:raise AdapterError('armed_preparation_required','Production preparation may update the Planning Scene; no motion is sent.')
            if self.skill_reader is None:raise AdapterError('skill_reader_required','Current evidence is required.')
            catalog=self.skill_reader.call('get_available_skills',{'snapshot_id':args['snapshot_id']})
            payload['catalog']=catalog
            if args['skill']=='move_to_observation_pose' and not any(
                    row.get('name')=='move_to_observation_pose' and row.get('available') is True
                    for row in catalog.get('skills',[])):
                return {'status':'rejected','execution_prepared':False,'hardware_commands':0,
                    'failure_reason':'observation_reference_unavailable',
                    'snapshot_id':args['snapshot_id'],
                    'next_step':'Check live D415 and the current unladen reference. Resolve contact, release or unknown execution before using this pose.'}
            if args['skill']=='approach':
                from .recovery import preparation_context
                preparation_context(self.skill_reader.stage_evidence.current(snap),catalog.get('task_context') or {},snap['snapshot_id'])
                if self.grasp_preview is None:raise AdapterError('preview_required','Current generated grasp preview is required.')
                saved=self.grasp_preview.previews.get(args.get('preview_id'))
                if saved is None:raise AdapterError('preview_required','Generate a current prepare_grasp_preview first with visually selected bbox_1000 or per-camera camera_regions; then retry. A unique same-snapshot preview is automatically bound; no target ROI is inferred.')
                preview,_=saved
                if preview.get('snapshot_id')!=snap['snapshot_id']:raise AdapterError('preview_snapshot_mismatch','Generate a preview for this snapshot.')
                if 'candidate_ids' in args and 'candidate_id' in args:raise AdapterError('invalid_arguments','Use candidate_id or ordered candidate_ids, not both.')
                ids=args.get('candidate_ids',([args['candidate_id']] if 'candidate_id' in args else []))
                if not ids and args.get('search_scope','selected')=='selected':
                    raise AdapterError('candidate_required','Explicit selection requires candidate_id(s); use search_scope=task for permitted task coverage.')
                catalog_by_id={c['candidate_id']:c for c in preview['candidates']}
                if any(cid not in catalog_by_id for cid in ids):raise AdapterError('candidate_required','Every selected ID must belong to this generated preview.')
                from .candidate_scope import select, permitted
                key=(args['snapshot_id'],args['preview_id'])
                scope=args.get('search_scope','selected')
                excluded=self.searched_ids(key)
                constraints=args.get('task_constraints',{})
                if scope=='remaining':
                    excluded=excluded | self.evaluated.get(key,set())
                    if not excluded or key not in self.coverage_constraints:
                        raise AdapterError('coverage_required','No previous checks for this snapshot and preview.')
                    previous=self.coverage_constraints[key]
                    constraints={**previous, **constraints}
                    if any(permitted(c,constraints) and not permitted(c,previous)
                           for c in preview['candidates']):
                        raise AdapterError('invalid_arguments','remaining cannot expand previous task constraints.')
                    if excluded.intersection(ids):
                        raise AdapterError('candidate_already_checked','Use selected scope to re-prepare a compared choice.')
                try:
                    candidates=select(preview,ids,'task' if scope=='remaining' else scope,
                                      constraints,excluded)
                except ValueError as error:
                    raise AdapterError('invalid_arguments',str(error)) from error
                if not candidates:
                    return {'status':'rejected','failure_reason':'submitted_strategy_already_checked','hardware_commands':0,
                        'next_step':'Use another valid same-snapshot geometry or a genuinely different strategy; do not repeat these candidates unchanged.'}
                payload.update(compare_only=args.get("compare_only",False),preview=preview,candidate=candidates[0],candidates=candidates,search_mode=args.get('search_mode','representative'),
                    search_budget_seconds=args.get('search_budget_seconds',90),
                    task_constraints=constraints,search_scope=args.get('search_scope','selected'),
                    preferred_candidate_ids=ids)
        from .task_evidence import persist
        payload['snapshot_reference']=persist(snap)
        argv=['/usr/bin/python3',str(RUNNER),'--skill',args['skill'],'--bundle-id',parent,'--prepare']
        def produce(data):
            raw=json.dumps(data)
            if len(raw.encode())>2*1024*1024:raise AdapterError('preparation_too_large','Observation metadata exceeds producer limit.')
            with execution_process_scope(tuple(argv)):
                result=subprocess.run(argv,input=raw,cwd=ROOT,capture_output=True,text=True,check=False)
            if result.returncode:raise AdapterError('preparation_failed','Fixed producer failed; no execution requested.')
            output=json.loads(result.stdout)
            if data.get('preview'):
                pid=data['preview'].get('preview_id');output['search_preview_id']=pid
                self.record_coverage(data, output)
                self.equivalent_candidates.setdefault((args['snapshot_id'],pid),set()).update(output.get('duplicate_candidate_ids',[]))
                if len(self.equivalent_candidates)>8:self.equivalent_candidates.pop(next(iter(self.equivalent_candidates)))
                if output.get('status')=='rejected' and output.get('checked_candidate_ids'):
                    self.failed_candidates.setdefault((args['snapshot_id'],pid),set()).update(output['checked_candidate_ids'])
            return output
        search_remaining=args.get('search_budget_seconds',90)
        body=produce(payload)
        search_remaining-=body.get('search',{}).get('elapsed_seconds',0)
        if (args['skill']=='approach' and args.get('search_scope','selected')=='task' and args.get('search_mode','representative')=='representative'
                and body.get('status')=='rejected' and body.get('candidate_results')
                and not body.get('search',{}).get('planning_request_unconfirmed')):
            # Only reuse another independently generated geometry from the SAME
            # dual-camera snapshot and the SAME model-selected strategies.
            from copy import deepcopy
            strategies={c['strategy'] for c in payload['candidates']}
            alternatives=payload['preview'].get('dual_camera_evidence',{}).get('per_camera',{})
            attempts=[{'preview_id':payload['preview'].get('preview_id'),'status':body['status'],
                       'artifacts':body.get('artifacts'),'search':body.get('search')}]
            for camera,evidence in alternatives.items():
                pid=evidence.get('preview_id')
                saved=self.grasp_preview.previews.get(pid)
                if not evidence.get('candidate_generated') or not saved or pid==payload['preview']['preview_id']:continue
                other=saved[0]
                if other.get('snapshot_id')!=snap['snapshot_id']:continue
                from .candidate_scope import permitted
                choices=[c for c in other.get('candidates',[]) if permitted(c,args.get('task_constraints',{}))
                         and c['candidate_id'] not in self.searched_ids((args['snapshot_id'],pid))]
                if not choices:continue
                remaining_budget=search_remaining
                if remaining_budget<=0:break
                alternate=deepcopy(payload);alternate.update(preview=other,candidate=choices[0],candidates=choices,search_budget_seconds=remaining_budget,preferred_candidate_ids=[])
                body=produce(alternate)
                search_remaining-=body.get('search',{}).get('elapsed_seconds',0)
                attempts.append({'camera':camera,'preview_id':pid,'status':body.get('status'),
                                 'artifacts':body.get('artifacts'),'search':body.get('search')})
                if body.get('status')=='prepared':break
                if body.get('search',{}).get('planning_request_unconfirmed'):break
            body['local_search_attempts']=attempts
        if args['skill']=='approach' and body.get('status')=='rejected' and body.get('candidate_results') is not None:
            key=(args['snapshot_id'],body.get('search_preview_id',args['preview_id']))
            seen=self.failed_candidates.setdefault(key,set())
            seen.update(c for c in body.get('checked_candidate_ids',args.get('candidate_ids',[args.get('candidate_id')])) if c)
            if len(self.failed_candidates)>8:self.failed_candidates.pop(next(iter(self.failed_candidates)))
            recovery=body.get('recovery')
            if recovery is not None:
                excluded=self.searched_ids(key)
                if args.get('search_scope')=='remaining':
                    excluded=excluded | self.evaluated.get(key,set())
                remaining=[c for c in recovery['unsubmitted_candidates'] if c['candidate_id'] not in excluded]
                recovery.update(unsubmitted_candidates=remaining,unsubmitted_count=len(remaining),
                    cumulative_submitted_count=len(seen),search_exhausted=not remaining)
        if body.get('status')=='prepared' and self.skill_reader is not None:
            prepared=body['result']
            if len(self.skill_reader.prepared_contexts)>=8:
                self.skill_reader.prepared_contexts.pop(next(iter(self.skill_reader.prepared_contexts)))
            self.skill_reader.prepared_contexts[args['snapshot_id']]=prepared
        return body

    def review(self,snapshot,assessment):
        """Present available current evidence, not a new physical admission rule.

        Missing stationarity verification does not imply motion or disappearance.
        The Agent must inspect the paired views; this routine never promotes null.
        """
        contradicted=assessment['target_still_applicable'] is False
        evidence=snapshot.get('decision_evidence') or {}
        previews=[]
        if self.grasp_preview is not None:
            for preview,_ in self.grasp_preview.previews.values():
                if preview.get('snapshot_id')==snapshot['snapshot_id']:
                    previews.append({k:preview.get(k) for k in ('preview_id','camera_name','revision',
                        'candidate_generated','geometry_validated','failure_type','blockers','support_comparison')})
        return {'status':'target_review','target_applicability':'contradicted' if contradicted else 'unknown',
            'snapshot_id':snapshot['snapshot_id'],
            'revisions':{c:f.get('revision') for c,f in snapshot['frames'].items()},
            'review_evidence':evidence,'same_snapshot_geometry_reviews':previews,
            'missing_evidence':([] if evidence else ['snapshot_has_no_temporal_decision_evidence']),
            'hardware_commands':0,'execution_prepared':False,'task_terminal':False,
            'next_step':('Reobserve and generate a new candidate from the changed scene; do not reuse the old execution bundle.' if contradicted else
                'Inspect current dual RGB-D and the conditional earlier reference in this snapshot. Query images by this snapshot_id without recapturing. If evidence supports continued applicability, cite it in a new assessment; otherwise use existing geometry preview with current camera ROIs. If evidence remains insufficient, report the precise gap. Unknown itself is not evidence of target movement.'),
            'limitation':'No correspondence, contact or stationarity is certified by this review; all original executor guards remain required.'}
