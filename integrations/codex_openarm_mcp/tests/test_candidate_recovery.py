"""Offline coverage feedback; never picks a candidate or executes."""
import importlib.util
from pathlib import Path


def test_failed_batch_reports_remaining_without_selecting():
    path=Path(__file__).resolve().parents[1]/'execution_worker/task_preparation.py'
    spec=importlib.util.spec_from_file_location('task_recovery_test',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    candidates=[{'candidate_id':'p:'+str(i),'strategy':'auto'} for i in range(3)]
    report={'candidates':[{'result':{'error':'path_collision','failed_stage':'final_approach_dense_check'}}]}
    r=m.candidate_recovery({'candidates':candidates},candidates[:1],report)
    assert r['unsubmitted_count']==2 and not r['search_exhausted'] and not r['task_terminal']
    assert [c['candidate_id'] for c in r['unsubmitted_candidates']]==['p:1','p:2']
    assert r['failed_stage_counts']=={'final_approach_dense_check':1}
    assert 'selected_candidate' not in r
