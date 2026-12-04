"""One saved-evidence Agent decision. No hardware I/O or motion dispatch."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'external/openarm_agent'))
from openarm_agent.vlm import GPTBackend

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--current',type=Path);a=ap.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    current=a.current or a.session/'multimodal_closure_geometry_complete';prior=a.session/'final_target_recovery'
    e=json.loads((current/'evidence.json').read_text());g=json.loads((prior/'automatic_geometry.json').read_text())
    surface=g['surface'];t=np.array(e['actual_tcp_fk']);normal=np.array(surface['normal_base']);center=np.array(surface['top_center_base_m'])-.025*normal
    corners=np.r_[np.array(surface['footprint_base_m']),np.array(surface['footprint_base_m'])-.05*normal]
    local=(corners-t[:3,3])@t[:3,:3];center_local=(center-t[:3,3])@t[:3,:3]
    historical={'source':str(prior/'automatic_geometry.json'),'revision':g['revision'],'depth_evidence':g['depth_evidence'],'surface':surface,
      'target_center_tcp_m_if_object_unchanged':center_local.tolist(),'target_bounds_tcp_m_if_object_unchanged':[local.min(0).tolist(),local.max(0).tolist()],
      'nominal_contact_center_error_tcp_mm_if_object_unchanged':((center_local-np.array(e['contact_offset_m']))*1000).tolist(),
      'limitations':['Earlier same-session RGB-D object estimate, not a fresh fit. Object stationarity must be judged against before/after images; not asserted.','Uses historical camera registration, nominal 50 mm cube and nominal contact offset. No independent physical accuracy bound.','No full closing-sweep collision certificate.']}
    paths=[prior/'d415.jpg',prior/'d435.jpg',current/'d415.jpg',current/'d435.jpg']
    evidence={'current':e,'earlier_target_estimate':historical,'image_order':['earlier D415 before final approach','earlier D435 before final approach','latest saved D415 after approach','latest saved D435 after approach'],
      'image_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},'evaluation_scope':'offline decision on these saved observations only; no live execution authorization'}
    prompt='''You are the visual manipulation Agent. Decide whether the supplied observations support ATTEMPTING jaw closure at the observed pose. This is a pre-closure action decision, not certification of successful contact, lift, or task success. No operator verdict is provided.
Use the temporal evidence: earlier depth-supported object estimate, before/after dual-camera images, actual joint FK, measured finger slide and nominal finger envelopes. Earlier object geometry may remain useful through occlusion if images support the same stationary target; state that assumption explicitly and reject it if contradicted. A failed new top-plane fit is missing new measurement, not evidence the earlier object disappeared or moved. Evaluate image consistency yourself.
Open jaws normally have visible gaps; contact is an expected result of closing, not a prerequisite. One finger is normally outside the wrist view. Predict hidden geometry from the model with uncertainty; do not label it observed. Missing depth is uncertainty, not automatically an obstacle or a veto. Equally, do not approve solely from FK arrival or ignore evidence of misalignment/table interference.
Judge target containment along the closing direction, usable pad/face overlap and any observed or predicted obstruction. Explicitly distinguish evidence supporting an attempt, unresolved uncertainty acceptable for an attempt, and a concrete blocker needing correction. An observation action should name the specific missing fact and why it changes closure feasibility. You may choose grasp, observe_local, observe_global or prepare_grasp; no answer is preferred. Do not issue hardware commands. Do not invent force limits, contact sensors or safety mechanisms not supplied. Grasp/lift success requires later feedback.
Return JSON {"next_skill":string,"grasp_ready":boolean,"supporting_evidence":[],"contradicting_evidence":[],"temporal_geometry_assessment":string,"attempt_uncertainties":[],"concrete_blockers":[],"reason":string}. CURRENT AND TEMPORAL EVIDENCE:
'''+json.dumps(evidence,ensure_ascii=False)
    (a.output/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2));(a.output/'prompt.txt').write_text(prompt)
    b=GPTBackend();answer,_=b.complete(prompt,images=[p.read_bytes() for p in paths],max_tokens=1500)
    if answer.get('next_skill') not in ['grasp','observe_local','observe_global','prepare_grasp'] or type(answer.get('grasp_ready')) is not bool:raise ValueError('invalid Agent decision')
    if answer['grasp_ready']!=(answer['next_skill']=='grasp'):raise ValueError('inconsistent Agent decision')
    report={'answer':answer,'call':b.last_call,'hardware_commands':0,'execution_authorized':False,'single_call':True}
    (a.output/'decision.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(answer,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
