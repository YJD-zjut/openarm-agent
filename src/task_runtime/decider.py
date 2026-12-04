"""One current-state prompt builder; no fixed 'near closed' or old PID prose."""
import json
from pathlib import Path


def decision_payload(state, choices):
    return {'goal':state['goal'],'phase':state['phase'],'state_version':state['version'],
        'available_skills':list(choices),
        'parameter_contracts':{
          'prepare_grasp':'camera_id, bbox_1000, semantic_target_id, grasp_strategy; optional destination_selection {camera_id, polygon_1000}',
          'grasp':'optional prepared candidate_id; explicit grasp_ready and concrete_blockers for existing closure admission. If absent, return at closing-region boundary without repeating completed motion.',
          'transport':'camera_id, polygon_1000 for the destination, unless a destination selection is already retained',
          'prepare_place':'camera_id, polygon_1000 for the destination; programs solve support geometry and TCP pose',
          'place':'execute prepared placement/release bundle; no model-generated robot XYZ',
          'verify_grasp':'assessment {revision, verdict, evidence_used, object_between_fingers}',
          'verify_place':'assessment {revision, verdict, evidence_used, object_left_gripper, object_in_target_region, object_supported, camera_id, bbox_1000, semantic_target_id} for fresh object localization',
        },'current_robot':state['robot'],'robot_feedback_provenance':state.get('robot_provenance'),
        'current_observation':state['observation'],
        'retained_objects_with_provenance':state['objects'],
        'prepared_artifacts':state['artifacts'],'last_skill_result':state['last_result'],
        'instructions':[
          'Choose a registered whole skill, target, strategy or prepared candidate.',
          'Programs compute precise coordinates and complete skill internals without further model calls.',
          'Use actual current robot feedback. Do not infer gripper state from an earlier phase.',
          'Frame revisions identify evidence; a new frame ID alone does not mean the object moved.',
          'Retained geometry is historical evidence, not a fresh measurement; report conflicts/uncertainty.',
          'Action completion is not grasp/place success. Verification needs new visual/depth evidence.',
          'For verify_grasp/verify_place put your assessment in parameters.assessment: revision, verdict confirmed/failed/uncertain, evidence_used. For grasp include object_between_fingers; for place include object_left_gripper, object_in_target_region, object_supported. Preserve uncertainty. The program uses observed object geometry, never desired placement pose, to update the world.',
          'Do not invent execution thresholds, contact exemptions, or stop rules.',
          'Do not emit code, shell commands, controller gains, or operator millimetre directions.',
        ]}


class GPTTaskDecider:
    def __init__(self, backend): self.backend=backend

    def decide(self, state, choices):
        payload = decision_payload(state,choices); images=[]
        for frame in (state.get('observation') or {}).get('frames',{}).values():
            if 'image' in frame:
                images.append(Path(frame['image']).read_bytes())
                # Depth remains available as raw artifacts; display is created here.
                if 'depth' in frame:
                    import cv2,numpy as np
                    meta=next(iter(frame['robot_state']['rgbd'].values()))
                    intr=meta['intrinsics'];z=np.frombuffer(Path(frame['depth']).read_bytes(),dtype='<f4').reshape(intr['height'],intr['width'])
                    valid=np.isfinite(z)&(z>0);scaled=np.nan_to_num(np.clip(z/1.5,0,1)*255).astype(np.uint8)
                    viz=cv2.applyColorMap(scaled,cv2.COLORMAP_TURBO);viz[~valid]=0
                    cv2.putText(viz,'aligned depth Z: 0..1.5m; black invalid',(5,20),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
                    _,png=cv2.imencode('.png',viz);images.append(png.tobytes())
        prompt=('Choose the next whole skill using this task session. RGB and aligned-depth visualizations are paired per camera. '
                'Return JSON {"skill":string,"parameters":object,"reason":string}. '
                'A logical skill executes to completion or failure before another decision. '
                +json.dumps(payload,ensure_ascii=False))
        answer,_=self.backend.complete(prompt,images=images,max_tokens=1000)
        if answer.get('skill') not in choices or not isinstance(answer.get('parameters'),dict):
            raise ValueError('invalid_task_decision')
        # Backend raw response is logged by the session caller, never interpreted as code.
        return answer
