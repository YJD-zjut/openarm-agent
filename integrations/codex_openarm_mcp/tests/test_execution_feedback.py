"""Offline feedback semantics; no ROS/CAN/actuator calls."""
import csv,importlib.util,json
from pathlib import Path


def worker():
 p=Path(__file__).resolve().parents[1]/'execution_worker/execution_feedback.py'
 spec=importlib.util.spec_from_file_location('motion_feedback_test',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_passive_zero_sends_cannot_hide_interrupted_controller_publication(tmp_path,monkeypatch):
 m=worker();monkeypatch.setattr(m,'MARKER',tmp_path/'marker.json');directory=tmp_path/'bundle';out=directory/'execution'/'correction';out.mkdir(parents=True)
 columns=['elapsed_s','wall_ns']+['q_published'+str(j) for j in range(1,8)]+['p'+axis+'_actual' for axis in 'xyz']
 with (out/'motion.csv').open('w') as stream:
  w=csv.DictWriter(stream,fieldnames=columns);w.writeheader()
  for t in (0,1):w.writerow(dict(elapsed_s=t,wall_ns=100+t,**{'q_published'+str(j):t*.1 for j in range(1,8)},**{'p'+axis+'_actual':t*.01 for axis in 'xyz'}))
 result={'status':'aborted','evidence':{'CAN_sends':0}}
 (directory/'execution/result.json').write_text(json.dumps(result))
 evidence=m.register_interruption(directory,{'skill':'visual_align','driver_pid':5},result)
 assert evidence['motion_started'] and evidence['passive_CAN_sends_is_not_actuator_count']
 assert json.loads(m.MARKER.read_text())['requires_reference_reconciliation']


def test_absent_motion_record_is_unknown_not_proof_of_no_motion(tmp_path):
 r=worker().motion_evidence(tmp_path)
 assert r['motion_started'] is None
