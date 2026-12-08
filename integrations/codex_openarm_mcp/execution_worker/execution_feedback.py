"""Describe interrupted publications truthfully; never authorize or send motion."""
import csv,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
MARKER=ROOT/'integrations/codex_openarm_mcp/runtime/interrupted_motion.json'


def motion_evidence(directory):
    execution = Path(directory) / 'execution'
    direct = execution / 'motion.csv'
    files = [direct] if direct.is_file() else list(execution.glob('*/motion.csv'))
    if not files:return {'motion_started':None,'reason':'no_controller_motion_record','passive_CAN_sends_is_not_actuator_count':True}
    path=files[-1]
    if path.stat().st_size>16*1024*1024:raise ValueError('motion_record_too_large')
    rows=list(csv.DictReader(path.open()))
    if not rows:return {'motion_started':None,'reason':'empty_controller_motion_record','passive_CAN_sends_is_not_actuator_count':True}
    published=[[float(r['q_published'+str(j)]) for r in rows] for j in range(1,8)]
    spans=[max(x)-min(x) for x in published];a,b=rows[0],rows[-1]
    moveit_path = execution / 'moveit' / 'execution.json'
    moveit_completed = False
    if moveit_path.is_file():
        moveit = json.loads(moveit_path.read_text())
        moveit_completed = moveit.get('arm_goal_submitted') is True and moveit.get('success') is True
    return {'motion_started':moveit_completed or any(span>0 for span in spans),
        'moveit_completed_before_correction':moveit_completed,'controller_rows':len(rows),
        'elapsed_s':float(b['elapsed_s']),'last_wall_ns':int(b['wall_ns']),
        'published_joint_spans_rad':spans,
        'encoder_FK_displacement_mm':{axis:(float(b['p'+axis+'_actual'])-float(a['p'+axis+'_actual']))*1000 for axis in 'xyz'},
        'source_csv':str(path),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'passive_CAN_sends_is_not_actuator_count':True,
        'meaning':'Changing published references recorded during an interrupted controller run; not arrival or task success.'}


def register_interruption(directory,manifest,result):
    evidence=motion_evidence(directory)
    if result.get('status')=='succeeded' or evidence.get('motion_started') is not True:return evidence
    path=Path(directory)/'execution/result.json'
    marker={'source':'original_guarded_executor_interrupted_motion','driver_pid':manifest['driver_pid'],
        'bundle_id':Path(directory).name,'skill':manifest['skill'],'motion_last_wall_ns':evidence['last_wall_ns'],
        'result_path':str(path),'result_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'motion_evidence':evidence,'requires_reference_reconciliation':True,'motion_completed':False}
    MARKER.parent.mkdir(parents=True,exist_ok=True);temp=MARKER.with_suffix('.tmp');temp.write_text(json.dumps(marker,indent=2));temp.replace(MARKER)
    return evidence
