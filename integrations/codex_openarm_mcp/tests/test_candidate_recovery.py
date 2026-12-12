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


def test_success_and_comparison_share_coverage_but_not_execution(monkeypatch):
    from openarm_mcp.skill_preparation import SkillPreparation
    from openarm_mcp import table_evidence
    from copy import deepcopy
    def gaps(_, rows):
        return {}, [dict(left=c['left'],right=c['right']) for c in rows]
    monkeypatch.setattr(table_evidence,'preview_gaps',gaps)
    p=SkillPreparation(None)
    candidates=[dict(candidate_id=f'p:{i}',strategy=strategy,left=l,right=r)
                for i,(strategy,l,r) in enumerate([('oblique',3,5),('oblique',10,1),
                                                  ('oblique',5,5),('side',8,8),('top_down',7,9)])]
    data=dict(snapshot={'snapshot_id':'s'},preview={'preview_id':'p','candidates':candidates},
              task_constraints={'strategies':['oblique','top_down']})
    original=deepcopy(data)
    out=dict(status='prepared',nominal_finger_table={'candidate_id':'p:0'})
    p.record_coverage(data,out)
    assert out['alternative_review']['remaining_count']==3
    assert {r['candidate_id'] for r in out['alternative_review']['representatives']}=={'p:2','p:4'}
    out=dict(status='compared',checked=[{'id':'p:2'},{'id':'p:4','error':'search_budget_exhausted'}])
    p.record_coverage(data,out)
    assert out['alternative_review']['remaining_count']==2
    assert not p.searched_ids(('s','p'))  # successful comparisons may be prepared
    assert data==original
    data['snapshot']['snapshot_id']='other'
    out=dict(status='compared',checked=[])
    p.record_coverage(data,out)
    assert out['alternative_review']['remaining_count']==4
    out=dict(status='rejected',failure_reason='planning_request_unconfirmed')
    p.record_coverage(data,out)
    assert 'alternative_review' not in out
